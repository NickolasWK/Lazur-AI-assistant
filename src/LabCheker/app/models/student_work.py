from datetime import datetime

from sqlalchemy import String, Text, ForeignKey, DateTime
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base, utc_now


class StudentWork(Base):
    __tablename__ = "student_works"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)

    lab_id: Mapped[int] = mapped_column(
        ForeignKey("labs.id"),
        nullable=False,
        index=True
    )

    student_id: Mapped[str | None] = mapped_column(
        String(100), nullable=True
    )

    source_code: Mapped[str] = mapped_column(Text, nullable=False)

    submitted_at: Mapped[datetime] = mapped_column(
        DateTime, default=utc_now
    )

    lab = relationship("Lab", back_populates="student_works")
    evaluations = relationship(
        "Evaluation", back_populates="student_work"
    )