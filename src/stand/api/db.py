import os
from collections.abc import Iterator
from datetime import UTC, datetime

from sqlalchemy import JSON, URL, DateTime, ForeignKey, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker


class Base(DeclarativeBase):
    pass


class Run(Base):
    __tablename__ = "experiments"
    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
    config: Mapped[str]
    mode: Mapped[str]
    model: Mapped[str]
    dataset: Mapped[str]
    budget: Mapped[int]
    queries: Mapped[int] = mapped_column(default=0)
    status: Mapped[str] = mapped_column(default="active")
    greeting: Mapped[str]
    cost_usd: Mapped[float | None]
    declared: Mapped[list[str]] = mapped_column(JSON)


class Exchange(Base):
    __tablename__ = "turns"
    run_id: Mapped[int] = mapped_column(ForeignKey("experiments.id"), primary_key=True)
    step: Mapped[int] = mapped_column(primary_key=True)
    question: Mapped[str]
    reply: Mapped[str]


def database_url() -> str | URL:
    return os.getenv("DATABASE_URL") or URL.create(
        "postgresql+psycopg",
        username="stand",
        password=os.environ["POSTGRES_PASSWORD"],
        host="db",
        database="stand",
    )


def sessions() -> sessionmaker[Session]:
    return sessionmaker(create_engine(database_url(), pool_pre_ping=True), expire_on_commit=False)


def get_db() -> Iterator[Session]:
    with factory() as db:
        yield db


factory = sessions()
