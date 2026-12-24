from datetime import datetime

from sqlalchemy import String, Text, DateTime
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base, utc_now


class Lab(Base):
    __tablename__ = "labs"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    catalog_id: Mapped[str | None] = mapped_column(String(100), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=utc_now
    )

    criteria = relationship(
        "Criterion", back_populates="lab", cascade="all, delete-orphan"
    )
    student_works = relationship(
        "StudentWork", back_populates="lab"
    )
