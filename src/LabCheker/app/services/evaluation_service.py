from app.models.evaluation_result import EvaluationResult
import json

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.lab import Lab
from app.models.criterion import Criterion
from app.models.student_work import StudentWork
from app.models.evaluation import Evaluation
from app.schemas.evaluation import EvaluationCreate


async def create_evaluation(
    session: AsyncSession,
    data: EvaluationCreate
) -> Evaluation:

    # Находим лабораторную работу или создаём демонстрационную
    result = await session.execute(
        select(Lab).order_by(Lab.id).limit(1)
    )
    lab = result.scalar_one_or_none()

    if lab is None:
        lab = Lab(
            title="Лабораторная работа",
            description="Лабораторная работа для проверки кода студентов"
        )
        session.add(lab)
        await session.flush()

    # Сохраняем критерии проверки
    criterion = Criterion(
        lab_id=lab.id,
        title="Критерии проверки",
        description=data.criteria_markdown,
        position=1
    )
    session.add(criterion)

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
        criteria_markdown=data.criteria_markdown,
        source_code=data.source_code,
        status="pending"
    )

    session.add(evaluation)

    await session.commit()
    await session.refresh(evaluation)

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
        result_json = (
            json.loads(stored_result.result_json)
            if stored_result.result_json
            else None
        )

        feedback = stored_result.feedback_markdown
        error = stored_result.error_message

    else:
        # Совместимость со старыми записями
        result_json = (
            json.loads(evaluation.result_json)
            if evaluation.result_json
            else None
        )

        feedback = evaluation.feedback_markdown
        error = evaluation.error_message

    return {
        "id": evaluation.id,
        "status": evaluation.status,
        "result_json": result_json,
        "feedback_markdown": feedback,
        "error_message": error
    }
