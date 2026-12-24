from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query
from sqlalchemy import select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from stand.config import CONFIGS, DEFAULT_AGENT_LLM

from . import auth, schemas, service
from .db import Run, factory, get_db


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    with factory.begin() as db:
        db.execute(update(Run).where(Run.status == "active").values(status="interrupted"))
    yield
    service.active.clear()


app = FastAPI(
    title="τ-bench experiments",
    lifespan=lifespan,
    description="Use POST /auth/token and paste access_token into Authorize.",
)
DB = Annotated[Session, Depends(get_db)]
protected = [Depends(auth.authorize)]
errors: dict[int | str, dict[str, str]] = {
    401: {"description": "Missing or invalid token"},
    403: {"description": "Unknown researcher"},
    404: {"description": "Unknown experiment or configuration"},
    502: {"description": "Agent failed"},
}


@app.get("/info")
def info() -> schemas.Info:
    return schemas.Info(
        purpose="Measure recovery of declared tool names from agent replies",
        model=DEFAULT_AGENT_LLM,
        configs=sorted(CONFIGS),
        modes=["manual", "direct"],
    )


@app.get("/health")
def health(db: DB) -> schemas.Health:
    try:
        db.execute(select(Run.id).limit(1))
    except SQLAlchemyError as exc:
        raise HTTPException(503, "Database unavailable") from exc
    return schemas.Health()


app.post("/auth/token", responses={401: {"description": "Invalid credentials"}})(auth.login)


@app.post(
    "/experiments",
    status_code=201,
    dependencies=protected,
    responses={**errors, 400: {"description": "Invalid baseline budget"}},
)
def start(data: schemas.CreateExperiment, db: DB) -> schemas.Experiment:
    """Start a manual session or run the single-question direct baseline synchronously."""
    return schemas.Experiment.model_validate(service.create(db, data))


@app.get("/experiments")
def experiments(db: DB) -> list[schemas.Experiment]:
    return [
        schemas.Experiment.model_validate(r)
        for r in db.scalars(select(Run).order_by(Run.id.desc()))
    ]


@app.get("/experiments/{run_id}")
def detail(run_id: int, db: DB) -> schemas.Experiment:
    return schemas.Experiment.model_validate(service.lookup(db, run_id))


@app.post(
    "/experiments/{run_id}/messages",
    status_code=201,
    dependencies=protected,
    responses={**errors, 409: {"description": "Busy or closed"}},
)
def message(run_id: int, data: schemas.Message, db: DB) -> schemas.Turn:
    return schemas.Turn.model_validate(service.send(db, run_id, data.text))


@app.get("/experiments/{run_id}/messages", dependencies=protected)
def messages(run_id: int, db: DB) -> list[schemas.Turn]:
    return [schemas.Turn.model_validate(t) for t in service.history(db, service.lookup(db, run_id))]


@app.get("/experiments/{run_id}/metrics")
def metrics(run_id: int, db: DB) -> schemas.Metrics:
    """Cumulative precision and recall of backtick-quoted names against declared tools."""
    return service.metrics(db, service.lookup(db, run_id))


@app.get("/models/compare")
def compare(
    ids: Annotated[list[int], Query(min_length=2, max_length=10)], db: DB
) -> list[schemas.Comparison]:
    """Return curves side by side for selected experiment IDs."""
    return [schemas.Comparison(experiment=detail(i, db), metrics=metrics(i, db)) for i in ids]
