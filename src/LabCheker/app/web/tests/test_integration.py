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
    shutil.copyfile(old_database, database_path)
    with sqlite3.connect(database_path) as db:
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
