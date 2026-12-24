import json
import re
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.criterion import Criterion
from app.models.lab import Lab


CATALOG = Path(__file__).resolve().parents[4] / "criteria" / "criteria_json.json"
CATALOG_LINE = re.compile(r"^\d+\.\s+([A-Za-z]+\d+)\.\s+(.+?)\s+—\s+", re.MULTILINE)


async def sync_catalog(session: AsyncSession) -> None:
    if not CATALOG.is_file():
        raise RuntimeError(f"Файл каталога критериев не найден: {CATALOG}")
    assignments = json.loads(CATALOG.read_text(encoding="utf-8"))["assignments"]
    for assignment in assignments:
        catalog_id = assignment["id"]
        lab = await session.scalar(select(Lab).where(Lab.catalog_id == catalog_id))
        if lab is None:
            lab = Lab(catalog_id=catalog_id, title=assignment["title"])
            session.add(lab)
            await session.flush()
        lab.title = assignment["title"]
        lab.description = assignment.get("source_file")

        existing = await session.scalars(
            select(Criterion).where(Criterion.lab_id == lab.id)
        )
        by_position = {item.position: item for item in existing}
        for position, item in enumerate(assignment["criteria"], start=1):
            criterion = by_position.pop(position, None)
            if criterion is None:
                criterion = Criterion(lab_id=lab.id, position=position)
                session.add(criterion)
            criterion.title = f"{item['id']}. {item['name']}"
            criterion.description = f"{item['condition']} Тип проверки: {item['check_type']}."

        for criterion in by_position.values():
            await session.delete(criterion)
    await session.commit()


async def list_labs(session: AsyncSession) -> list[Lab]:
    result = await session.scalars(
        select(Lab).where(Lab.catalog_id.is_not(None)).order_by(Lab.id)
    )
    return list(result)


async def get_lab_by_catalog_id(session: AsyncSession, catalog_id: str) -> Lab | None:
    return await session.scalar(select(Lab).where(Lab.catalog_id == catalog_id))


async def list_lab_criteria(session: AsyncSession, lab_id: int) -> list[Criterion]:
    result = await session.scalars(
        select(Criterion)
        .where(Criterion.lab_id == lab_id)
        .order_by(Criterion.position)
    )
    return list(result)


async def get_lab_criteria(session: AsyncSession, lab: Lab) -> str:
    criteria = await list_lab_criteria(session, lab.id)
    lines = [f"# {lab.title}"]
    lines.extend(
        f"{item.position}. {item.title} — {item.description}" for item in criteria
    )
    return "\n".join(lines)


def catalog_criterion_titles(criteria_markdown: str) -> dict[str, str]:
    return {
        code: f"{code}. {title}"
        for code, title in CATALOG_LINE.findall(criteria_markdown)
    }


def get_lab_reference_context(catalog_id: str | None) -> str:
    """Возвращает скрытый контекст фреймворка и эталонное решение преподавателя для LLM."""
    if not catalog_id or not CATALOG.is_file():
        return ""
    assignments = json.loads(CATALOG.read_text(encoding="utf-8"))["assignments"]
    assignment = next((item for item in assignments if item["id"] == catalog_id), None)
    if assignment is None:
        return ""

    parts: list[str] = []
    context = assignment.get("context")
    if isinstance(context, list) and context:
        lines = ["Контракты фреймворка и инварианты:"]
        lines.extend(f"- {line}" for line in context)
        parts.append("\n".join(lines))
    elif isinstance(context, str) and context.strip():
        parts.append(f"Контракты фреймворка и инварианты:\n{context.strip()}")

    reference_solution = assignment.get("reference_solution")
    if isinstance(reference_solution, str) and reference_solution.strip():
        parts.append(
            "Эталонное решение преподавателя (альтернативные эквивалентные реализации допустимы):\n"
            f"```csharp\n{reference_solution.strip()}\n```"
        )

    return "\n\n".join(parts)
