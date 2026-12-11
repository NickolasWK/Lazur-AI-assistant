import json
import re
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.criterion import Criterion
from app.models.lab import Lab


CATALOG = Path(__file__).resolve().parents[4] / "criteria" / "criteria_json.json"
CATALOG_LINE = re.compile(r"^\d+\. ([A-Z]+\d+)\. (.+?) — ", re.MULTILINE)


async def sync_catalog(session: AsyncSession) -> None:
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


async def get_lab_criteria(session: AsyncSession, lab: Lab) -> str:
    criteria = await session.scalars(
        select(Criterion)
        .where(Criterion.lab_id == lab.id)
        .order_by(Criterion.position)
    )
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
