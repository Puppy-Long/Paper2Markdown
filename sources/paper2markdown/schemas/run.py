from __future__ import annotations

from datetime import datetime, timezone
from enum import StrEnum

from pydantic import BaseModel, Field


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class RunState(StrEnum):
    queued = "queued"
    running = "running"
    completed = "completed"
    failed = "failed"


class StageName(StrEnum):
    parsing = "parsing"
    structuring = "structuring"
    summarization = "summarization"
    search = "search"
    distillation = "distillation"
    retrieval = "retrieval"
    export = "export"


class StageStatus(StrEnum):
    pending = "pending"
    running = "running"
    completed = "completed"
    failed = "failed"
    skipped = "skipped"


class StageProgress(BaseModel):
    status: StageStatus = StageStatus.pending
    percent: int = Field(default=0, ge=0, le=100)
    message: str = ""


class RelevantArticleStatus(BaseModel):
    title: str
    work_id: str
    retrieval_status: str = "pending"
    citation: str = ""


class RelevantResearchStatus(BaseModel):
    message: str = "Waiting for parsing and summarization of the uploaded document"
    articles: list[RelevantArticleStatus] = Field(default_factory=list)
    retrieved_articles: list[RelevantArticleStatus] = Field(default_factory=list)
    downloads_complete: bool = False


class ComparisonArticleStatus(BaseModel):
    work_id: str
    title: str
    parsing: StageProgress = Field(default_factory=StageProgress)
    summarization: StageProgress = Field(default_factory=StageProgress)
    distillation: StageProgress = Field(default_factory=StageProgress)


class ComparisonStatus(BaseModel):
    threshold: float = 0.20
    articles: list[ComparisonArticleStatus] = Field(default_factory=list)
    reconstruction: StageProgress = Field(default_factory=StageProgress)


class RunError(BaseModel):
    stage: str
    message: str


class RunStatus(BaseModel):
    schema_version: str = "1.0"
    run_id: str
    pdf_name: str
    state: RunState = RunState.queued
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
    stages: dict[StageName, StageProgress] = Field(
        default_factory=lambda: {name: StageProgress() for name in StageName}
    )
    errors: list[RunError] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    relevant_research: RelevantResearchStatus = Field(default_factory=RelevantResearchStatus)
    comparison: ComparisonStatus = Field(default_factory=ComparisonStatus)
    output_url: str | None = None
