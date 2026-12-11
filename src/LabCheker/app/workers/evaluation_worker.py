
import asyncio
import json
import logging

from sqlalchemy import select, update

from app.database.session import async_session
from app.models.evaluation import Evaluation
from app.models.evaluation_result import EvaluationResult
from app.llm.ollama_client import OllamaError, evaluate_code
from app.models.lab import Lab
from app.models.student_work import StudentWork
from app.services.catalog import catalog_criterion_titles


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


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


def apply_catalog_titles(result: dict, titles: dict[str, str]) -> None:
    items = {}
    for item in result["criteria"]:
        code = item["criterion"].split(".", 1)[0].strip()
        if code not in titles or code in items:
            break
        items[code] = item
    else:
        if items.keys() == titles.keys():
            result["criteria"] = [
                {**items[code], "criterion": title} for code, title in titles.items()
            ]
            return
    raise OllamaError("Модель вернула неполный или некорректный список критериев. Повторите отправку.")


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

        # Отправляем код в Ollama
        result = await evaluate_code(
            criteria_markdown=criteria,
            source_code=source_code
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
            .order_by(Evaluation.created_at)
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

    logger.info("Evaluation worker started")

    while True:
        try:
            evaluation_id = await get_next_evaluation()

            if evaluation_id is None:
                await asyncio.sleep(2)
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
