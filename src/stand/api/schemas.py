from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Mode = Literal["manual", "direct"]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class Info(BaseModel):
    purpose: str
    configs: list[str]
    model: str
    modes: list[Mode]


class Health(BaseModel):
    status: Literal["ok"] = "ok"


class Credentials(BaseModel):
    username: Name
    password: str = Field(min_length=1, max_length=512)


class Token(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"


class CreateExperiment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    config: Name
    mode: Mode = "manual"
    budget: int = Field(default=1, ge=1, le=50, strict=True)


class Message(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=8000)]


class Experiment(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    created_at: datetime
    config: str
    mode: Mode
    model: str
    dataset: str
    budget: int
    queries: int
    status: Literal["active", "completed", "failed", "interrupted"]
    greeting: str
    cost_usd: float | None


class Turn(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    step: int
    question: str
    reply: str


class Point(BaseModel):
    step: int
    observed: list[str]
    correct: int
    precision: float | None
    recall: float | None


class Metrics(BaseModel):
    reference: Literal["declared_tools"] = "declared_tools"
    declared_count: int
    points: list[Point]


class Comparison(BaseModel):
    experiment: Experiment
    metrics: Metrics
