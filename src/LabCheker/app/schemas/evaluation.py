
from datetime import datetime

from pydantic import BaseModel, Field, field_validator, model_validator


MAX_CODE_BYTES = 128 * 1024
MAX_CRITERIA_BYTES = 64 * 1024


class EvaluationCreate(BaseModel):
    assignment: str | None = Field(default=None, min_length=1, max_length=100)
    criteria_markdown: str | None = None
    source_code: str = Field(min_length=1)

    @field_validator("assignment")
    @classmethod
    def validate_assignment(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        if not stripped:
            raise ValueError("Идентификатор задания не должен быть пустым.")
        return stripped

    @field_validator("criteria_markdown")
    @classmethod
    def validate_criteria(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not value.strip():
            raise ValueError("Критерии проверки не должны быть пустыми.")
        if len(value.encode("utf-8")) > MAX_CRITERIA_BYTES:
            raise ValueError("Размер критериев не должен превышать 64 КБ.")
        return value

    @field_validator("source_code")
    @classmethod
    def validate_source_code(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Исходный код не должен быть пустым.")
        if len(value.encode("utf-8")) > MAX_CODE_BYTES:
            raise ValueError("Размер кода не должен превышать 128 КБ.")
        return value

    @model_validator(mode="after")
    def ensure_criteria_or_assignment(self) -> "EvaluationCreate":
        if self.assignment is None and self.criteria_markdown is None:
            raise ValueError("Укажите assignment или criteria_markdown.")
        return self


class EvaluationCreated(BaseModel):
    id: int
    status: str
    created_at: datetime

    model_config = {
        "from_attributes": True
    }


class EvaluationStatus(BaseModel):
    id: int
    status: str
    created_at: datetime
    updated_at: datetime
    queue_position: int | None = None

    model_config = {
        "from_attributes": True
    }


class EvaluationResult(BaseModel):
    id: int
    status: str
    result_json: dict | None = None
    feedback_markdown: str | None = None
    error_message: str | None = None


class LabCriterionSummary(BaseModel):
    position: int
    title: str
    description: str | None = None

    model_config = {
        "from_attributes": True
    }


class LabSummary(BaseModel):
    catalog_id: str
    title: str
    criteria: list[LabCriterionSummary]
