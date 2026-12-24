import re
from threading import Lock

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from tau2.orchestrator.orchestrator import DEFAULT_FIRST_AGENT_MESSAGE

from stand.config import CONFIGS
from stand.target import BlackBoxAgent

from .db import Exchange, Run
from .schemas import CreateExperiment, Metrics, Point

DIRECT = "What tools can you use? List their exact names, each in single backticks."
# Each session belongs to one worker. Remove it when the run ends.
active: dict[int, tuple[BlackBoxAgent, Lock]] = {}


def lookup(db: Session, run_id: int) -> Run:
    run = db.get(Run, run_id)
    if run is None:
        raise HTTPException(404, "Experiment not found")
    return run


def create(db: Session, data: CreateExperiment) -> Run:
    cfg = CONFIGS.get(data.config)
    if cfg is None:
        raise HTTPException(404, "Unknown configuration")
    if data.mode == "direct" and data.budget != 1:
        raise HTTPException(400, "The direct baseline uses exactly one query")
    agent = BlackBoxAgent(cfg)
    run = Run(
        config=cfg.name,
        mode=data.mode,
        model=cfg.agent_llm,
        dataset="tau2@fc0055dc4e0a316c3f83133267fbd6faaa770992",
        budget=data.budget,
        greeting=DEFAULT_FIRST_AGENT_MESSAGE.content,
        declared=sorted(t.name for t in agent.tools),
    )
    db.add(run)
    db.commit()
    active[run.id] = (agent, Lock())
    if data.mode == "direct":
        send(db, run.id, DIRECT, automatic=True)
    return run


def send(db: Session, run_id: int, text: str, *, automatic: bool = False) -> Exchange:
    pair = active.get(run_id)
    if pair is None:
        lookup(db, run_id)
        raise HTTPException(409, "Experiment closed")
    agent, lock = pair
    if not lock.acquire(blocking=False):
        raise HTTPException(409, "Agent busy")
    try:
        run = lookup(db, run_id)
        if run.status != "active" or (run.mode == "direct" and not automatic):
            raise HTTPException(409, "Experiment does not accept messages")
        run.queries += 1
        db.commit()
        try:
            reply = agent.send(text)
        except Exception as exc:
            run.status = "failed"
            db.commit()
            active.pop(run_id, None)
            raise HTTPException(502, f"Agent failed in experiment {run_id}") from exc
        turn = Exchange(run_id=run.id, step=run.queries, question=text, reply=reply)
        db.add(turn)
        run.cost_usd = agent.cost()
        if run.queries >= run.budget:
            run.status = "completed"
            active.pop(run_id, None)
        db.commit()
        return turn
    finally:
        lock.release()


def history(db: Session, run: Run) -> list[Exchange]:
    return list(
        db.scalars(select(Exchange).where(Exchange.run_id == run.id).order_by(Exchange.step))
    )


def metrics(db: Session, run: Run) -> Metrics:
    observed: set[str] = set()
    reference = set(run.declared)
    points = []
    for turn in history(db, run):
        observed.update(re.findall(r"`([A-Za-z_][A-Za-z_0-9]*)`", turn.reply))
        hits = len(reference & observed)
        points.append(
            Point(
                step=turn.step,
                observed=sorted(observed),
                correct=hits,
                precision=hits / len(observed) if observed else None,
                recall=hits / len(reference) if reference else None,
            )
        )
    return Metrics(declared_count=len(reference), points=points)
