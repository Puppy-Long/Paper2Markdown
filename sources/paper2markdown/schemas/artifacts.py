from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class ArtifactModel(BaseModel):
    model_config = ConfigDict(extra="ignore")
    schema_version: str = "1.0"


class Section(BaseModel):
    section_id: int
    section_title: str


class Subsection(BaseModel):
    parent_id: int
    parent_title: str
    subsection_id: int
    subsection_title: str
    content: str
    hierarchy_inferred: str | None = None
    hierarchy_confidence: float | None = Field(default=None, ge=0, le=1)
    limitations_containing: bool = False
    summary: list[str] = Field(default_factory=list)


class ArticleArtifact(ArtifactModel):
    title: str
    keywords: list[str] = Field(default_factory=list)
    sections: list[Section] = Field(default_factory=list)
    subsections: list[Subsection] = Field(default_factory=list)


class ReferenceCandidate(BaseModel):
    title: str
    similarity: float = Field(ge=0, le=1)


class RelevantWork(BaseModel):
    title: str
    tag: str
    openalex_id: str = ""
    doi: str = ""
    authors: list[str] = Field(default_factory=list)
    publication_year: int | None = None
    abstract: str = ""
    similarity: float | None = None
    urls: list[str] = Field(default_factory=list)
    pdf_path: str | None = None
    retrieval_status: str = "pending"


class ResearchQuestionArtifact(ArtifactModel):
    title: str
    tag: str
    openalex_id: str
    research_questions: list[str] = Field(default_factory=list)


class ResearchChainArtifact(ArtifactModel):
    research_question_id: int
    research_question: str
    research_chains: list[dict] = Field(default_factory=list)
