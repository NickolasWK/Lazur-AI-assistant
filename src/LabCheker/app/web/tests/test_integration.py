import asyncio
import json
import shutil
import sqlite3
import time
from pathlib import Path
from threading import Event

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app import main
from app.database import session as database
from app.llm import ollama_client
from app.workers import evaluation_worker


@pytest.fixture
def database_path(tmp_path, monkeypatch):
    path = tmp_path / "test.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{path.as_posix()}")
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(database, "engine", engine)
    monkeypatch.setattr(database, "async_session", sessions)
    monkeypatch.setattr(main, "engine", engine)
    monkeypatch.setattr(main, "async_session", sessions)
    monkeypatch.setattr(evaluation_worker, "async_session", sessions)
    return path


def model_response(monkeypatch, handler):
    client_class = httpx.AsyncClient
    monkeypatch.setattr(
        ollama_client.httpx,
        "AsyncClient",
        lambda **options: client_class(transport=httpx.MockTransport(handler), **options),
    )


async def sample_result(request):
    payload = json.loads(request.content)
    criteria = payload["messages"][-1]["content"].split("\n\n")[0]
    items = []
    statuses = ["completed", "not_completed", "no_data"]
    for line in criteria.splitlines()[2:]:
        title = line.split(". ", 1)[-1].split(" — ", 1)[0]
        items.append({
            "criterion": title,
            "status": statuses[len(items) % len(statuses)],
            "explanation": "Пример ответа модели для автотеста.",
        })
    return httpx.Response(200, json={"message": {"content": json.dumps({
        "criteria": items,
        "summary": "Работа проверена.",
    }, ensure_ascii=False)}})


def submit(client, **options):
    response = client.post("/submit", follow_redirects=False, **options)
    assert response.status_code == 303, response.text
    return response.headers["location"]


def wait_result(client, location):
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        response = client.get(f"/api{location}/result")
        assert response.status_code == 200
        if response.json()["status"] in {"completed", "failed"}:
            return response.json()
        time.sleep(0.05)
    pytest.fail("Проверка не завершилась")


def test_form_worker_and_migrated_database(database_path, monkeypatch):
    old_database = Path(database.__file__).resolve().parents[2] / "labchecker.db"
    if old_database.exists():
        shutil.copyfile(old_database, database_path)
        with sqlite3.connect(database_path) as db:
            db.execute(
                "UPDATE evaluations SET status = 'failed' WHERE status IN ('pending', 'processing')"
            )
            db.commit()
            initial_rows = db.execute("SELECT id, result_json FROM evaluations").fetchall()
    else:
        with sqlite3.connect(database_path) as db:
            db.execute("""
                CREATE TABLE labs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title VARCHAR(255) NOT NULL,
                    description TEXT,
                    created_at DATETIME NOT NULL
                )
            """)
            db.execute("""
                CREATE TABLE evaluations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    status VARCHAR(20) NOT NULL DEFAULT 'pending',
                    criteria_markdown TEXT NOT NULL,
                    source_code TEXT NOT NULL,
                    result_json TEXT,
                    feedback_markdown TEXT,
                    error_message TEXT,
                    created_at DATETIME NOT NULL,
                    updated_at DATETIME NOT NULL
                )
            """)
            db.execute("""
                INSERT INTO evaluations (
                    status, criteria_markdown, source_code, result_json, created_at, updated_at
                ) VALUES (
                    'completed', '# Legacy', 'class Legacy {}', '{"criteria":[],"summary":"ok"}',
                    datetime('now'), datetime('now')
                )
            """)
            db.commit()
            initial_rows = db.execute("SELECT id, result_json FROM evaluations").fetchall()

    seen = Event()
    release = Event()

    async def delayed_model(request):
        payload = json.loads(request.content)
        assert "M01" in payload["messages"][-1]["content"]
        assert "SPOOFED" not in payload["messages"][-1]["content"]
        seen.set()
        while not release.is_set():
            await asyncio.sleep(0.02)
        return await sample_result(request)

    model_response(monkeypatch, delayed_model)
    with TestClient(main.app) as client:
        page = client.get("/")
        assert page.status_code == 200
        assert 'name="criteria_markdown"' not in page.text
        assert "Манипулятор" in page.text and "Benchmark" in page.text
        assert client.get("/static/style.css").status_code == 200
        source = 'class Program {} // <b>текст</b>'
        location = submit(client, data={
            "assignment": "manipulator",
            "source_code": source,
            "criteria_markdown": "SPOOFED",
        })
        try:
            assert seen.wait(5)
            waiting = client.get(location)
            assert "Обрабатывается" in waiting.text
            assert 'http-equiv="refresh"' in waiting.text
            assert client.get("/api/health").status_code == 200
        finally:
            release.set()
        result = wait_result(client, location)
        assert result["status"] == "completed", result
        assert len(result["result_json"]["criteria"]) == 8
        page = client.get(location).text
        assert "Выполнено" in page and "Не выполнено" in page
        assert "Недостаточно данных" in page
        assert source not in page and "&lt;b&gt;" in page

    with TestClient(main.app) as client:
        assert client.get(f"/api{location}/result").json() == result

    evaluation_id = int(location.rsplit("/", 1)[-1])
    with sqlite3.connect(database_path) as db:
        original_rows = db.execute(
            "SELECT id, result_json FROM evaluations WHERE id <> ?",
            (evaluation_id,),
        ).fetchall()
        assert original_rows == initial_rows
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
        row = db.execute("""
            SELECT l.catalog_id, sw.source_code, r.result_json
            FROM evaluations e
            JOIN student_works sw ON sw.id = e.student_work_id
            JOIN labs l ON l.id = sw.lab_id
            JOIN evaluation_results r ON r.evaluation_id = e.id
            WHERE e.id = ?
        """, (evaluation_id,)).fetchone()
        assert row[:2] == ("manipulator", source)
        assert json.loads(row[2]) == result["result_json"]
        assert db.execute("""
            SELECT count(*) FROM criteria c JOIN labs l ON l.id = c.lab_id
            WHERE l.catalog_id IS NOT NULL
        """).fetchone()[0] == 24


@pytest.mark.parametrize("filename,source,error", [
    ("work.exe", b"sample", "Выберите файл .cs или .txt."),
    ("empty.cs", b"", "Выбранный файл пуст."),
    ("bad.cs", b"\xff", "UTF-8"),
    ("large.cs", b"a" * (128 * 1024 + 1), "128 КБ"),
])
def test_bad_files(database_path, filename, source, error):
    with TestClient(main.app) as client:
        response = client.post(
            "/submit",
            data={"assignment": "benchmark", "source_code": "fallback"},
            files={"source_file": (filename, source, "text/plain")},
        )
    assert response.status_code == 422
    assert error in response.text


def test_upload_and_legacy_api(database_path, monkeypatch):
    model_response(monkeypatch, sample_result)
    with TestClient(main.app) as client:
        location = submit(
            client,
            data={"assignment": "benchmark", "source_code": "must be replaced"},
            files={"source_file": ("work.CS", "class Тест {}".encode("utf-8"), "text/plain")},
        )
        assert "class Тест {}" in client.get(location).text
        assert "must be replaced" not in client.get(location).text
        assert wait_result(client, location)["status"] == "completed"
        response = client.post("/api/evaluations", json={
            "criteria_markdown": "# Проверка\n1. Создать класс.",
            "source_code": "class Test {}",
        })
        assert response.status_code == 202
        assert wait_result(client, f"/evaluations/{response.json()['id']}")["status"] == "completed"
        assert client.get("/evaluations/99999").status_code == 404


@pytest.mark.parametrize("failure,expected", [
    ("timeout", "Модель не ответила вовремя"),
    ("invalid", "ответ в неверном формате"),
    ("incomplete", "неполный или некорректный список критериев"),
    ("missing", "Модель не найдена"),
])
def test_model_errors(database_path, monkeypatch, failure, expected):
    def fail(request):
        if failure == "timeout":
            raise httpx.ReadTimeout("private details", request=request)
        if failure == "missing":
            return httpx.Response(404)
        if failure == "incomplete":
            content = '{"criteria":[{"criterion":"B01","status":"completed","explanation":"ok"}],"summary":"ok"}'
            return httpx.Response(200, json={"message": {"content": content}})
        return httpx.Response(200, json={"message": {"content": "{}"}})

    model_response(monkeypatch, fail)
    with TestClient(main.app) as client:
        location = submit(client, data={"assignment": "benchmark", "source_code": "class P {}"})
        result = wait_result(client, location)
        assert result["status"] == "failed"
        assert expected in result["error_message"]
        assert expected in client.get(location).text
        assert "private details" not in client.get(location).text


def test_empty_and_unknown_assignment(database_path):
    with TestClient(main.app) as client:
        response = client.post("/submit", data={"assignment": "benchmark", "source_code": " "})
        assert response.status_code == 422
        assert "Добавьте код работы" in response.text
        response = client.post("/submit", data={"assignment": "unknown", "source_code": "class P {}"})
        assert response.status_code == 422
        assert "Выберите задание из списка" in response.text


def test_concurrent_multi_user_submissions(database_path, monkeypatch):
    first_started = Event()
    release_first = Event()
    processed_codes = []

    async def sequenced_model(request):
        payload = json.loads(request.content)
        user_content = payload["messages"][-1]["content"]
        processed_codes.append(user_content)
        if "BrowserOneCode" in user_content:
            first_started.set()
            while not release_first.is_set():
                await asyncio.sleep(0.02)
        return await sample_result(request)

    model_response(monkeypatch, sequenced_model)
    with TestClient(main.app) as client_one, TestClient(main.app) as client_two:
        source_one = "class BrowserOneCode {}"
        source_two = "class BrowserTwoCode {}"
        loc_one = submit(client_one, data={"assignment": "manipulator", "source_code": source_one})
        try:
            assert first_started.wait(5)
            loc_two = submit(client_two, data={"assignment": "benchmark", "source_code": source_two})
            assert loc_one != loc_two

            page_one = client_one.get(loc_one).text
            page_two = client_two.get(loc_two).text
            assert "Обрабатывается" in page_one
            assert "В очереди" in page_two
            assert source_one in page_one and source_two not in page_one
            assert source_two in page_two and source_one not in page_two
        finally:
            release_first.set()

        res_one = wait_result(client_one, loc_one)
        res_two = wait_result(client_two, loc_two)
        assert res_one["status"] == "completed"
        assert res_two["status"] == "completed"
        assert [c["criterion"].split(".", 1)[0] for c in res_one["result_json"]["criteria"]] == [
            f"M0{i}" for i in range(1, 9)
        ]
        assert [c["criterion"].split(".", 1)[0] for c in res_two["result_json"]["criteria"]] == [
            f"B0{i}" for i in range(1, 9)
        ]
        assert "BrowserOneCode" in processed_codes[0]
        assert "BrowserTwoCode" in processed_codes[1]


def test_localhost_bypasses_system_proxy(database_path, monkeypatch):
    monkeypatch.setenv("HTTP_PROXY", "socks4://127.0.0.1:10808")
    monkeypatch.setenv("HTTPS_PROXY", "socks4://127.0.0.1:10808")
    monkeypatch.setenv("ALL_PROXY", "socks4://127.0.0.1:10808")
    captured_trust_env = []
    client_class = httpx.AsyncClient

    def wrapped_client(**options):
        captured_trust_env.append(options.get("trust_env"))
        return client_class(transport=httpx.MockTransport(sample_result), **options)

    monkeypatch.setattr(ollama_client.httpx, "AsyncClient", wrapped_client)
    with TestClient(main.app) as client:
        location = submit(client, data={"assignment": "benchmark", "source_code": "class P {}"})
        result = wait_result(client, location)
        assert result["status"] == "completed"
    assert captured_trust_env == [False]


def test_resilient_catalog_title_matching_and_fences(database_path, monkeypatch):
    async def formatted_result(request):
        payload = json.loads(request.content)
        criteria = payload["messages"][-1]["content"].split("\n\n")[0]
        items = []
        for idx, line in enumerate(criteria.splitlines()[2:], start=1):
            code = line.split(". ", 2)[1]
            name = line.split(". ", 2)[2].split(" — ", 1)[0]
            if idx == 1:
                criterion_label = f"{code}: {name}"
            elif idx == 2:
                criterion_label = f"2. {code.lower()} - {name}"
            elif idx == 3:
                criterion_label = name
            else:
                criterion_label = f"{code}. {name}"
            items.append({
                "criterion": criterion_label,
                "status": "completed",
                "explanation": "Проверка формата.",
            })
        wrapped = "```json\n" + json.dumps({
            "criteria": items,
            "summary": "Готово.",
        }, ensure_ascii=False) + "\n```"
        return httpx.Response(200, json={"message": {"content": wrapped}})

    model_response(monkeypatch, formatted_result)
    with TestClient(main.app) as client:
        location = submit(client, data={"assignment": "manipulator", "source_code": "class P {}"})
        result = wait_result(client, location)
        assert result["status"] == "completed", result
        assert [c["criterion"].split(".", 1)[0] for c in result["result_json"]["criteria"]] == [
            f"M0{i}" for i in range(1, 9)
        ]


def test_api_labs_validation_and_queue_position(database_path, monkeypatch):
    first_started = Event()
    release_first = Event()

    async def delayed_model(request):
        payload = json.loads(request.content)
        if "FirstWork" in payload["messages"][-1]["content"]:
            first_started.set()
            while not release_first.is_set():
                await asyncio.sleep(0.02)
        return await sample_result(request)

    model_response(monkeypatch, delayed_model)
    with TestClient(main.app) as client:
        labs_resp = client.get("/api/labs")
        assert labs_resp.status_code == 200
        labs = labs_resp.json()
        assert len(labs) == 3
        assert {item["catalog_id"] for item in labs} == {
            "manipulator",
            "earth_and_digger",
            "benchmark",
        }

        assert client.post("/api/evaluations", json={
            "criteria_markdown": "   ",
            "source_code": "class A {}",
        }).status_code == 422
        assert client.post("/api/evaluations", json={
            "criteria_markdown": "1. Test",
            "source_code": "a" * (128 * 1024 + 1),
        }).status_code == 422
        assert client.post("/api/evaluations", json={
            "assignment": "unknown_lab",
            "source_code": "class A {}",
        }).status_code == 404

        first = client.post("/api/evaluations", json={
            "assignment": "benchmark",
            "criteria_markdown": "SPOOFED",
            "source_code": "class FirstWork {}",
        })
        assert first.status_code == 202
        first_id = first.json()["id"]
        try:
            assert first_started.wait(5)
            second = client.post("/api/evaluations", json={
                "criteria_markdown": "# Проверка\n1. Создать класс.",
                "source_code": "class SecondWork {}",
            })
            third = client.post("/api/evaluations", json={
                "criteria_markdown": "# Проверка\n1. Другой тест.",
                "source_code": "class ThirdWork {}",
            })
            assert second.status_code == 202 and third.status_code == 202
            s1 = client.get(f"/api/evaluations/{first_id}").json()
            s2 = client.get(f"/api/evaluations/{second.json()['id']}").json()
            s3 = client.get(f"/api/evaluations/{third.json()['id']}").json()
            assert s1["status"] == "processing" and s1["queue_position"] == 0
            assert s2["status"] == "pending" and s2["queue_position"] == 1
            assert s3["status"] == "pending" and s3["queue_position"] == 2
        finally:
            release_first.set()

        res_first = wait_result(client, f"/evaluations/{first_id}")
        assert res_first["status"] == "completed"
        assert [c["criterion"].split(".", 1)[0] for c in res_first["result_json"]["criteria"]] == [
            f"B0{i}" for i in range(1, 9)
        ]
        assert wait_result(client, f"/evaluations/{second.json()['id']}")["status"] == "completed"
        assert wait_result(client, f"/evaluations/{third.json()['id']}")["status"] == "completed"
        done_status = client.get(f"/api/evaluations/{first_id}").json()
        assert done_status["queue_position"] is None

    with sqlite3.connect(database_path) as db:
        assert db.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
        legacy_criteria_count = db.execute("""
            SELECT count(*) FROM criteria c JOIN labs l ON l.id = c.lab_id
            WHERE l.catalog_id IS NULL
        """).fetchone()[0]
        assert legacy_criteria_count == 1


def test_corrupted_json_and_interrupted_task_recovery(database_path, monkeypatch):
    model_response(monkeypatch, sample_result)
    with TestClient(main.app) as client:
        loc = submit(client, data={"assignment": "benchmark", "source_code": "class Recovery {}"})
        assert wait_result(client, loc)["status"] == "completed"
        eval_id = int(loc.rsplit("/", 1)[-1])

    with sqlite3.connect(database_path) as db:
        db.execute("UPDATE evaluation_results SET result_json = '{broken' WHERE evaluation_id = ?", (eval_id,))
        db.execute(
            "INSERT INTO evaluations (status, criteria_markdown, source_code, created_at, updated_at) "
            "VALUES ('processing', '# Проверка\n1. Критерий.', 'class Interrupted {}', datetime('now'), datetime('now'))"
        )
        interrupted_id = db.execute("SELECT last_insert_rowid()").fetchone()[0]
        db.commit()

    with TestClient(main.app) as client:
        resp = client.get(f"/api/evaluations/{eval_id}/result")
        assert resp.status_code == 200
        assert resp.json()["result_json"] is None
        res = wait_result(client, f"/evaluations/{interrupted_id}")
        assert res["status"] == "completed"


def test_ui_single_file_no_criteria_on_home_and_status_pills(database_path, monkeypatch):
    first_started = Event()
    release_first = Event()

    async def delayed_model(request):
        payload = json.loads(request.content)
        if "FirstUiWork" in payload["messages"][-1]["content"]:
            first_started.set()
            while not release_first.is_set():
                await asyncio.sleep(0.02)
        return await sample_result(request)

    model_response(monkeypatch, delayed_model)
    with TestClient(main.app) as client:
        home = client.get("/?assignment=benchmark").text
        assert 'type="file" name="source_file"' in home
        assert "multiple" not in home
        assert 'maxlength="131072"' not in home
        assert "M01" not in home and "B01" not in home and "D01" not in home
        assert 'value="benchmark" selected' in home
        assert client.get("/?assignment=nonexistent").status_code == 200

        loc_one = submit(client, data={"assignment": "manipulator", "source_code": "class FirstUiWork {}"})
        try:
            assert first_started.wait(5)
            loc_two = submit(client, data={"assignment": "benchmark", "source_code": "class SecondUiWork {}"})
            waiting_two = client.get(loc_two).text
            assert "Позиция в очереди: 1" in waiting_two
            assert "<noscript><meta http-equiv=\"refresh\"" in waiting_two
            assert "/api/evaluations/" in waiting_two
        finally:
            release_first.set()

        assert wait_result(client, loc_one)["status"] == "completed"
        assert wait_result(client, loc_two)["status"] == "completed"

        done_page = client.get(loc_one).text
        assert "Лабораторная работа «Манипулятор»" in done_page
        assert "pill--completed" in done_page
        assert "pill--not_completed" in done_page
        assert "pill--no_data" in done_page
        assert "report-summary" not in done_page
        assert "filter-bar" not in done_page
        assert "Эталонное решение преподавателя" not in done_page
        assert "GetOffset" not in done_page
        assert "/?assignment=manipulator" in done_page
        assert "Скопировать отчёт" in done_page
        assert "Скачать .md" in done_page


def test_hidden_reference_context_sent_only_to_model(database_path, monkeypatch):
    captured = {}

    async def capture_model(request):
        payload = json.loads(request.content)
        captured["system"] = payload["messages"][0]["content"]
        captured["user"] = payload["messages"][-1]["content"]
        return await sample_result(request)

    model_response(monkeypatch, capture_model)
    with TestClient(main.app) as client:
        labs_text = client.get("/api/labs").text
        assert "reference_solution" not in labs_text
        assert "Эталонное решение преподавателя" not in labs_text
        assert "class Player : ICreature" not in labs_text

        loc = submit(client, data={"assignment": "earth_and_digger", "source_code": "class Stub {}"})
        res = wait_result(client, loc)
        assert res["status"] == "completed"
        page_text = client.get(loc).text
        assert "Эталонное решение преподавателя" not in page_text
        assert "Контракты фреймворка" not in page_text
        assert "DeadInConflict(ICreature conflictedObject) => true" not in page_text

    assert "C#" in captured["system"]
    assert "class Player : ICreature" in captured["system"]
    assert "каскадные" in captured["system"]
    assert "альтернативные эквивалентные реализации допустимы" in captured["system"]
    assert "DeadInConflict" in captured["user"]
    assert "0 <= x < Game.MapWidth" in captured["user"]
    assert "Эталонное решение преподавателя" in captured["user"]
    schema_props = list(ollama_client.CriterionResult.model_json_schema()["properties"].keys())
    assert schema_props.index("explanation") < schema_props.index("status")
