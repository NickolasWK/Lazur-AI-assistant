import asyncio

from sqlalchemy import func, select

from app.database.session import async_session
from app.models.criterion import Criterion
from app.models.evaluation import Evaluation
from app.models.evaluation_result import EvaluationResult
from app.models.lab import Lab
from app.models.student_work import StudentWork
from app.schemas.evaluation import EvaluationCreate
from app.services.evaluation_service import create_evaluation


async def main():
    async with async_session() as session:
        data = EvaluationCreate(
            criteria_markdown="1. Реализован класс Program\n2. Присутствует метод Main",
            source_code='using System;\nclass Program { static void Main() { Console.WriteLine("Hello"); } }',
        )
        evaluation = await create_evaluation(session, data)
        print(f"Created evaluation #{evaluation.id}, work #{evaluation.student_work_id}, status={evaluation.status}")

    async with async_session() as session:
        for model in (Lab, Criterion, StudentWork, Evaluation, EvaluationResult):
            count = await session.scalar(select(func.count()).select_from(model))
            print(f"{model.__tablename__}: {count}")

        evaluation = await session.scalar(select(Evaluation).order_by(Evaluation.id.desc()).limit(1))
        work = await session.get(StudentWork, evaluation.student_work_id)
        lab = await session.get(Lab, work.lab_id)
        criteria = (await session.scalars(select(Criterion).where(Criterion.lab_id == lab.id))).all()
        print(f"Linked lab: {lab.title}, criteria: {len(criteria)}")


if __name__ == "__main__":
    asyncio.run(main())
