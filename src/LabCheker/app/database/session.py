
from datetime import datetime, timezone
import os
from pathlib import Path

from sqlalchemy import event

from sqlalchemy.ext.asyncio import (
    create_async_engine,
    async_sessionmaker,
    AsyncSession
)
from sqlalchemy.orm import DeclarativeBase


def utc_now() -> datetime:
    """Возвращает текущее время в UTC без tzinfo для совместимости с SQLite DATETIME."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


DEFAULT_DB_PATH = Path(__file__).resolve().parents[2] / "labchecker.db"
DB_PATH = Path(os.getenv("LAZUR_DB_PATH", str(DEFAULT_DB_PATH))).resolve()
DATABASE_URL = f"sqlite+aiosqlite:///{DB_PATH.as_posix()}"


class Base(DeclarativeBase):
    pass


engine = create_async_engine(
    DATABASE_URL,
    echo=False,
    connect_args={"timeout": 15},
)


@event.listens_for(engine.sync_engine, "connect")
def enable_foreign_keys(connection, record):
    cursor = connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA busy_timeout=15000")
    cursor.execute("PRAGMA synchronous=NORMAL")
    cursor.close()


async_session = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False
)


async def get_session():
    async with async_session() as session:
        yield session


async def init_db():
    # Регистрируем все модели SQLAlchemy
    from app.models import (
        Lab,
        Criterion,
        StudentWork,
        Evaluation,
        EvaluationResult
    )

    async with engine.begin() as connection:
        await connection.exec_driver_sql("PRAGMA journal_mode=WAL")
        # Создаём отсутствующие таблицы
        await connection.run_sync(Base.metadata.create_all)

        # Проверяем наличие нового столбца
        result = await connection.exec_driver_sql(
            "PRAGMA table_info(evaluations)"
        )

        columns = [row[1] for row in result.fetchall()]

        # Добавляем связь со студенческой работой,
        # если её ещё нет
        if "student_work_id" not in columns:
            await connection.exec_driver_sql("""
                ALTER TABLE evaluations
                ADD COLUMN student_work_id INTEGER
                REFERENCES student_works(id)
            """)

        # Создаём индекс
        await connection.exec_driver_sql("""
            CREATE INDEX IF NOT EXISTS
            ix_evaluations_student_work_id
            ON evaluations(student_work_id)
        """)

        lab_columns = await connection.exec_driver_sql("PRAGMA table_info(labs)")
        if "catalog_id" not in {row[1] for row in lab_columns}:
            await connection.exec_driver_sql("ALTER TABLE labs ADD COLUMN catalog_id VARCHAR(100)")
        await connection.exec_driver_sql("""
            CREATE UNIQUE INDEX IF NOT EXISTS ix_labs_catalog_id
            ON labs(catalog_id)
        """)
