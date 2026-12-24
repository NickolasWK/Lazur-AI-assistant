import asyncio
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from sqlalchemy import update

from app.api.routes import labs_router, router as api_router
from app.database.session import async_session, engine, init_db
from app.models.evaluation import Evaluation
from app.services.catalog import sync_catalog
from app.web.routes import ROOT, router as web_router
from app.workers.evaluation_worker import run_worker


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    async with async_session() as session:
        await sync_catalog(session)
        await session.execute(
            update(Evaluation).where(Evaluation.status == "processing").values(status="pending")
        )
        await session.commit()

    worker_task = asyncio.create_task(run_worker())
    try:
        yield
    finally:
        worker_task.cancel()
        with suppress(asyncio.CancelledError):
            await worker_task
        with suppress(Exception):
            async with async_session() as session:
                await session.execute(
                    update(Evaluation)
                    .where(Evaluation.status == "processing")
                    .values(status="pending")
                )
                await session.commit()
        await engine.dispose()


app = FastAPI(title="Lazur", version="1.0.0", lifespan=lifespan)
app.include_router(api_router)
app.include_router(labs_router)
app.include_router(web_router)
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")


@app.get("/api/health")
async def health():
    return {"status": "ok"}
