
import asyncio

from sqlalchemy import select, func

from app.database.session import async_session
from app.models.lab import Lab
from app.models.criterion import Criterion
from app.models.student_work import StudentWork
from app.models.evaluation import Evaluation
from app.models.evaluation_result import EvaluationResult
from app.schemas.evaluation import EvaluationCreate
from app.services.evaluation_service import create_evaluation


async def main():
    async with async_session() as session:

        # Отправляем тестовую работу через наш сервис
        data = EvaluationCreate(
            criteria_markdown="1. Наличие класса Main\n2. Корректность кода",
            source_code="public class Main { public static void main(String[] args) { System.out.println(\"Hello\"); } }"
        )

        evaluation = await create_evaluation(session, data)

        print("\nПРОВЕРКА СОЗДАНИЯ:")
        print("Evaluation ID:", evaluation.id)
        print("Student Work ID:", evaluation.student_work_id)
        print("Status:", evaluation.status)

    # Проверяем сохранённые записи
    async with async_session() as session:

        for model in [Lab, Criterion, StudentWork, Evaluation, EvaluationResult]:
            count = await session.scalar(
                select(func.count()).select_from(model)
            )
            print(f"{model.__tablename__}: {count} записей")

        result = await session.execute(
            select(Evaluation).order_by(Evaluation.id.desc()).limit(1)
        )
        evaluation = result.scalar_one()

        print("\nПРОВЕРКА СВЯЗЕЙ:")

        work = await session.get(StudentWork, evaluation.student_work_id)

        print("Проверка связана с работой:", work is not None)
        print("Работа связана с лабораторной:", work.lab_id if work else None)

        lab = await session.get(Lab, work.lab_id)

        print("Лабораторная:", lab.title)

        criteria = await session.execute(
            select(Criterion).where(Criterion.lab_id == lab.id)
        )

        print("Критерии:", len(criteria.scalars().all()))


if __name__ == "__main__":
    asyncio.run(main())
