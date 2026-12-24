
import asyncio
from contextlib import suppress
import json
import logging
import re

from sqlalchemy import select, update

from app.database.session import async_session
from app.models.evaluation import Evaluation
from app.models.evaluation_result import EvaluationResult
from app.llm.ollama_client import OllamaError, evaluate_code
from app.models.lab import Lab
from app.models.student_work import StudentWork
from app.services.catalog import catalog_criterion_titles, get_lab_reference_context


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

_CRITERION_PREFIX_RE = re.compile(r"^(?:\d+\.\s*)?([A-Za-z]+\d+)\b")
_CRITERION_ANY_CODE_RE = re.compile(r"\b([A-Za-z]+\d+)\b")
_worker_wake: tuple[asyncio.AbstractEventLoop, asyncio.Event] | None = None


def notify_new_evaluation() -> None:
    """Мгновенно пробуждает воркер при добавлении новой задачи в очередь."""
    if _worker_wake is None:
        return
    loop, event = _worker_wake
    if loop.is_closed():
        return
    try:
        running_loop = asyncio.get_running_loop()
    except RuntimeError:
        running_loop = None
    if running_loop is loop:
        event.set()
    else:
        loop.call_soon_threadsafe(event.set)


def create_feedback(result: dict) -> str:
    """Формирует Markdown-отчёт по результатам проверки."""

    lines = [
        "# Результаты проверки лабораторной работы",
        "",
        "## Проверка критериев",
        ""
    ]

    for item in result["criteria"]:
        lines.extend([
            f"### {item['criterion']}",
            f"**Статус:** {item['status']}",
            "",
            item["explanation"],
            ""
        ])

    lines.extend([
        "## Общий итог",
        "",
        result["summary"]
    ])

    return "\n".join(lines)


async def save_evaluation_result(
    session,
    evaluation: Evaluation,
    result_json: str | None = None,
    feedback: str | None = None,
    error_message: str | None = None
):
    """Сохраняет результат в отдельную таблицу."""

    evaluation_result = await session.scalar(
        select(EvaluationResult).where(
            EvaluationResult.evaluation_id == evaluation.id
        )
    )

    if evaluation_result is None:
        evaluation_result = EvaluationResult(
            evaluation_id=evaluation.id
        )
        session.add(evaluation_result)

    evaluation_result.result_json = result_json
    evaluation_result.feedback_markdown = feedback
    evaluation_result.error_message = error_message


def _normalize_criterion_name(value: str) -> str:
    stripped = re.sub(r"^\d+\.\s*", "", value.strip())
    prefix_match = _CRITERION_PREFIX_RE.match(stripped)
    if prefix_match:
        rest = stripped[prefix_match.end():].lstrip(" .:—-\t")
        if rest:
            stripped = rest
    return " ".join(stripped.casefold().split())


def _resolve_criterion_code(
    raw_criterion: str,
    titles: dict[str, str],
    name_to_code: dict[str, str],
) -> str | None:
    prefix_match = _CRITERION_PREFIX_RE.match(raw_criterion)
    if prefix_match:
        candidate = prefix_match.group(1).upper()
        if candidate in titles:
            return candidate
    by_name = name_to_code.get(_normalize_criterion_name(raw_criterion))
    if by_name is not None:
        return by_name
    any_match = _CRITERION_ANY_CODE_RE.search(raw_criterion)
    if any_match:
        candidate = any_match.group(1).upper()
        if candidate in titles:
            return candidate
    return None


def apply_catalog_titles(result: dict, titles: dict[str, str]) -> None:
    name_to_code = {
        _normalize_criterion_name(title): code
        for code, title in titles.items()
    }
    items: dict[str, dict] = {}
    for item in result["criteria"]:
        raw_criterion = str(item.get("criterion", "")).strip()
        code = _resolve_criterion_code(raw_criterion, titles, name_to_code)
        if code is None or code in items:
            raise OllamaError(
                "Модель вернула неполный или некорректный список критериев. Повторите отправку."
            )
        items[code] = item

    if items.keys() != titles.keys():
        raise OllamaError(
            "Модель вернула неполный или некорректный список критериев. Повторите отправку."
        )

    result["criteria"] = [
        {**items[code], "criterion": title} for code, title in titles.items()
    ]


async def process_evaluation(evaluation_id: int):
    """Обрабатывает одну задачу."""

    try:
        # Получаем данные задачи
        async with async_session() as session:
            evaluation = await session.get(
                Evaluation,
                evaluation_id
            )

            if evaluation is None:
                return

            criteria = evaluation.criteria_markdown
            work = None
            if evaluation.student_work_id is not None:
                work = await session.get(StudentWork, evaluation.student_work_id)
            source_code = work.source_code if work else evaluation.source_code
            lab = await session.get(Lab, work.lab_id) if work else None

            reference_context = (
                get_lab_reference_context(lab.catalog_id)
                if lab is not None and lab.catalog_id
                else ""
            )

        # Отправляем код в Ollama
        result = await evaluate_code(
            criteria_markdown=criteria,
            source_code=source_code,
            reference_context=reference_context,
        )

        # Проверяем структуру ответа
        if not isinstance(result.get("criteria"), list):
            raise ValueError(
                "Invalid LLM response: criteria must be a list"
            )

        if not isinstance(result.get("summary"), str):
            raise ValueError(
                "Invalid LLM response: summary must be a string"
            )

        if lab is not None and lab.catalog_id:
            titles = catalog_criterion_titles(criteria)
            apply_catalog_titles(result, titles)

        feedback = create_feedback(result)

        result_json = json.dumps(
            result,
            ensure_ascii=False
        )

        # Сохраняем результат в отдельную таблицу
        async with async_session() as session:
            evaluation = await session.get(
                Evaluation,
                evaluation_id
            )

            if evaluation is not None:
                await save_evaluation_result(
                    session=session,
                    evaluation=evaluation,
                    result_json=result_json,
                    feedback=feedback
                )

                # Временно сохраняем старые поля
                # для совместимости с существующим API
                evaluation.result_json = result_json
                evaluation.feedback_markdown = feedback
                evaluation.error_message = None
                evaluation.status = "completed"

                await session.commit()

        logger.info(
            "Evaluation %s completed",
            evaluation_id
        )

    except Exception as error:
        message = str(error) if isinstance(error, OllamaError) else "Не удалось обработать работу."
        logger.exception(
            "Evaluation %s failed",
            evaluation_id
        )

        async with async_session() as session:
            evaluation = await session.get(
                Evaluation,
                evaluation_id
            )

            if evaluation is not None:
                await save_evaluation_result(
                    session=session,
                    evaluation=evaluation,
                    error_message=message
                )

                evaluation.error_message = message
                evaluation.status = "failed"

                await session.commit()


async def get_next_evaluation():
    """Атомарно забирает одну ожидающую задачу."""

    async with async_session() as session:
        result = await session.execute(
            select(Evaluation.id)
            .where(Evaluation.status == "pending")
            .order_by(Evaluation.created_at, Evaluation.id)
            .limit(1)
        )

        evaluation_id = result.scalar_one_or_none()

        if evaluation_id is None:
            return None

        claim = await session.execute(
            update(Evaluation)
            .where(
                Evaluation.id == evaluation_id,
                Evaluation.status == "pending"
            )
            .values(status="processing")
        )

        await session.commit()

        if claim.rowcount == 1:
            return evaluation_id

        return None


async def run_worker():
    """Постоянно проверяет очередь и обрабатывает задачи."""
    global _worker_wake

    logger.info("Evaluation worker started")
    wake_event = asyncio.Event()
    _worker_wake = (asyncio.get_running_loop(), wake_event)

    try:
        while True:
            try:
                evaluation_id = await get_next_evaluation()

                if evaluation_id is None:
                    wake_event.clear()
                    evaluation_id = await get_next_evaluation()
                    if evaluation_id is None:
                        with suppress(asyncio.TimeoutError):
                            await asyncio.wait_for(wake_event.wait(), timeout=2.0)
                        continue

                logger.info(
                    "Processing evaluation %s",
                    evaluation_id
                )

                await process_evaluation(evaluation_id)

            except asyncio.CancelledError:
                logger.info("Evaluation worker stopped")
                raise

            except Exception:
                logger.exception("Worker error")
                await asyncio.sleep(2)
    finally:
        _worker_wake = None
