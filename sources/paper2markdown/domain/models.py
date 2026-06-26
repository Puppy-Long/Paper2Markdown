from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True, slots=True)
class Document:
    name: str
    path: Path
    media_type: str = "application/pdf"


@dataclass(frozen=True, slots=True)
class ResearchQuestion:
    text: str
    sources: tuple[str, ...] = field(default_factory=tuple)
