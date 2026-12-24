
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_session
from app.schemas.evaluation import (
    EvaluationCreate,
    EvaluationCreated,
    EvaluationStatus,
    EvaluationResult,
    LabSummary,
)
from app.services.catalog import get_lab_by_catalog_id, list_lab_criteria, list_labs
from app.services.evaluation_service import (
    QueueFullError,
    create_evaluation,
    get_evaluation,
    get_evaluation_result,
    get_queue_position,
)


router = APIRouter(
    prefix="/api/evaluations",
    tags=["Evaluations"]
)

labs_router = APIRouter(
    prefix="/api/labs",
    tags=["Labs"]
)


@labs_router.get(
    "",
    response_model=list[LabSummary]
)
async def get_labs(
    session: AsyncSession = Depends(get_session)
):
    labs = await list_labs(session)
    summaries = []
    for lab in labs:
        criteria = await list_lab_criteria(session, lab.id)
        summaries.append(
            LabSummary(
                catalog_id=lab.catalog_id or "",
                title=lab.title,
                criteria=criteria,
            )
        )
    return summaries


@router.post(
    "",
    response_model=EvaluationCreated,
    status_code=status.HTTP_202_ACCEPTED
)
async def create(
    data: EvaluationCreate,
    session: AsyncSession = Depends(get_session)
):
    lab = None
    if data.assignment is not None:
        lab = await get_lab_by_catalog_id(session, data.assignment)
        if lab is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Assignment not found"
            )
    try:
        return await create_evaluation(session, data, lab=lab)
    except QueueFullError as error:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(error)
        ) from error


@router.get(
    "/{evaluation_id}",
    response_model=EvaluationStatus
)
async def get_status(
    evaluation_id: int,
    session: AsyncSession = Depends(get_session)
):
    evaluation = await get_evaluation(
        session,
        evaluation_id
    )

    if evaluation is None:
        raise HTTPException(
            status_code=404,
            detail="Evaluation not found"
        )

    queue_position = await get_queue_position(session, evaluation)
    return EvaluationStatus(
        id=evaluation.id,
        status=evaluation.status,
        created_at=evaluation.created_at,
        updated_at=evaluation.updated_at,
        queue_position=queue_position,
    )


@router.get(
    "/{evaluation_id}/result",
    response_model=EvaluationResult
)
async def get_result(
    evaluation_id: int,
    session: AsyncSession = Depends(get_session)
):
    result = await get_evaluation_result(
        session,
        evaluation_id
    )

    if result is None:
        raise HTTPException(
            status_code=404,
            detail="Evaluation not found"
        )

    return result
