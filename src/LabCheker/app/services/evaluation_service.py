import json
import logging
import os

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.criterion import Criterion
from app.models.evaluation import Evaluation
from app.models.evaluation_result import EvaluationResult
from app.models.lab import Lab
from app.models.student_work import StudentWork
from app.schemas.evaluation import EvaluationCreate
from app.services.catalog import get_lab_criteria
from app.workers.evaluation_worker import notify_new_evaluation


logger = logging.getLogger(__name__)


def _parse_max_queue() -> int:
    raw = os.getenv("LAZUR_MAX_QUEUE_SIZE", "200")
    try:
        value = int(raw)
        if value > 0:
            return value
    except ValueError:
        pass
    return 200


MAX_PENDING_QUEUE = _parse_max_queue()


class QueueFullError(Exception):
    """Очередь проверок временно заполнена."""


def _safe_load_json(raw: str | None) -> dict | None:
    if not raw:
        return None
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        logger.warning("Corrupted result_json in database")
        return None
    return parsed if isinstance(parsed, dict) else None


async def create_evaluation(
    session: AsyncSession,
    data: EvaluationCreate,
    *,
    lab: Lab | None = None,
) -> Evaluation:
    active_count = await session.scalar(
        select(func.count()).select_from(Evaluation).where(
            Evaluation.status.in_(("pending", "processing"))
        )
    )
    if (active_count or 0) >= MAX_PENDING_QUEUE:
        raise QueueFullError("Очередь проверок заполнена. Попробуйте отправить работу позже.")

    if lab is not None and lab.catalog_id:
        criteria_markdown = await get_lab_criteria(session, lab)
    else:
        criteria_markdown = data.criteria_markdown or ""

    # Старые клиенты API передают свои критерии.
    if lab is None:
        lab = await session.scalar(
            select(Lab).where(Lab.catalog_id.is_(None)).order_by(Lab.id).limit(1)
        )
        if lab is None:
            lab = Lab(title="Лабораторная работа")
            session.add(lab)
            await session.flush()
            session.add(Criterion(
                lab_id=lab.id,
                title="Пользовательские критерии",
                description="Критерии передаются в запросе API",
                position=1,
            ))

    # Сохраняем исходный код студента
    student_work = StudentWork(
        lab_id=lab.id,
        source_code=data.source_code
    )
    session.add(student_work)
    await session.flush()

    # Создаём проверку
    evaluation = Evaluation(
        student_work_id=student_work.id,
        criteria_markdown=criteria_markdown,
        source_code=data.source_code,
        status="pending"
    )

    session.add(evaluation)

    await session.commit()
    await session.refresh(evaluation)
    notify_new_evaluation()

    return evaluation


async def get_evaluation(
    session: AsyncSession,
    evaluation_id: int
) -> Evaluation | None:

    result = await session.execute(
        select(Evaluation).where(
            Evaluation.id == evaluation_id
        )
    )

    return result.scalar_one_or_none()


async def get_evaluation_lab(
    session: AsyncSession,
    evaluation: Evaluation,
) -> Lab | None:
    if evaluation.student_work_id is None:
        return None
    return await session.scalar(
        select(Lab)
        .join(StudentWork, StudentWork.lab_id == Lab.id)
        .where(StudentWork.id == evaluation.student_work_id)
    )


async def get_queue_position(
    session: AsyncSession,
    evaluation: Evaluation,
) -> int | None:
    if evaluation.status == "processing":
        return 0
    if evaluation.status != "pending":
        return None
    ahead = await session.scalar(
        select(func.count()).select_from(Evaluation).where(
            Evaluation.status == "pending",
            or_(
                Evaluation.created_at < evaluation.created_at,
                and_(
                    Evaluation.created_at == evaluation.created_at,
                    Evaluation.id < evaluation.id,
                ),
            ),
        )
    )
    return (ahead or 0) + 1


async def get_evaluation_result(
    session: AsyncSession,
    evaluation_id: int
) -> dict | None:

    evaluation = await get_evaluation(
        session,
        evaluation_id
    )

    if evaluation is None:
        return None

    stored_result = await session.scalar(
        select(EvaluationResult).where(
            EvaluationResult.evaluation_id == evaluation_id
        )
    )

    if stored_result is not None:
        result_json = _safe_load_json(stored_result.result_json)
        feedback = stored_result.feedback_markdown
        error = stored_result.error_message

    else:
        # Совместимость со старыми записями
        result_json = _safe_load_json(evaluation.result_json)
        feedback = evaluation.feedback_markdown
        error = evaluation.error_message

    return {
        "id": evaluation.id,
        "status": evaluation.status,
        "result_json": result_json,
        "feedback_markdown": feedback,
        "error_message": error
    }
