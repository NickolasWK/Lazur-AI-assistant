from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_session
from app.schemas.evaluation import EvaluationCreate, MAX_CODE_BYTES
from app.services.catalog import get_lab_criteria, list_labs
from app.services.evaluation_service import (
    QueueFullError,
    create_evaluation,
    get_evaluation,
    get_evaluation_lab,
    get_evaluation_result,
    get_queue_position,
)


ROOT = Path(__file__).resolve().parent
MAX_CODE = MAX_CODE_BYTES
router = APIRouter(include_in_schema=False)
templates = Jinja2Templates(directory=ROOT / "templates")
Session = Annotated[AsyncSession, Depends(get_session)]


def form_page(request, labs, code="", selected_lab="", error=None, status_code=None):
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={"labs": labs, "code": code, "selected_lab": selected_lab, "error": error},
        status_code=status_code if status_code is not None else (422 if error else 200),
    )


@router.get("/", response_class=HTMLResponse)
async def index(request: Request, session: Session, assignment: str = ""):
    labs = await list_labs(session)
    selected_lab = assignment if any(lab.catalog_id == assignment for lab in labs) else ""
    return form_page(request, labs, selected_lab=selected_lab)


async def read_source_file(file: UploadFile) -> str:
    try:
        if Path(file.filename or "").suffix.lower() not in {".cs", ".txt"}:
            raise ValueError("Выберите файл .cs или .txt.")
        content = await file.read(MAX_CODE + 1)
        if len(content) > MAX_CODE:
            raise ValueError("Размер файла не должен превышать 128 КБ.")
        source = content.decode("utf-8-sig")
        if not source.strip():
            raise ValueError("Выбранный файл пуст.")
        return source
    except UnicodeDecodeError as error:
        raise ValueError("Сохраните файл в кодировке UTF-8 и повторите отправку.") from error
    finally:
        await file.close()


@router.post("/submit", response_class=HTMLResponse)
async def submit(
    request: Request,
    session: Session,
    assignment: Annotated[str, Form()] = "",
    source_code: Annotated[str, Form()] = "",
    source_file: Annotated[UploadFile | None, File()] = None,
):
    labs = await list_labs(session)
    lab = next((item for item in labs if item.catalog_id == assignment), None)
    try:
        if source_file is not None and source_file.filename:
            source_code = await read_source_file(source_file)
        if lab is None:
            raise ValueError("Выберите задание из списка.")
        if not source_code.strip():
            raise ValueError("Добавьте код работы или выберите файл.")
        if len(source_code.encode("utf-8")) > MAX_CODE:
            raise ValueError("Размер кода не должен превышать 128 КБ.")
    except ValueError as error:
        return form_page(request, labs, source_code, assignment, str(error))

    criteria = await get_lab_criteria(session, lab)
    try:
        evaluation = await create_evaluation(
            session,
            EvaluationCreate(criteria_markdown=criteria, source_code=source_code),
            lab=lab,
        )
    except QueueFullError as error:
        return form_page(request, labs, source_code, assignment, str(error), status_code=429)
    return RedirectResponse(f"/evaluations/{evaluation.id}", status_code=303)


@router.get("/evaluations/{evaluation_id}", response_class=HTMLResponse)
async def result_page(request: Request, evaluation_id: int, session: Session):
    evaluation = await get_evaluation(session, evaluation_id)
    if evaluation is None:
        raise HTTPException(status_code=404, detail="Работа не найдена")
    result = await get_evaluation_result(session, evaluation_id)
    queue_position = await get_queue_position(session, evaluation)
    lab = await get_evaluation_lab(session, evaluation)
    return templates.TemplateResponse(
        request=request,
        name="result.html",
        context={
            "evaluation": evaluation,
            "result": result,
            "queue_position": queue_position,
            "lab": lab,
        },
    )
