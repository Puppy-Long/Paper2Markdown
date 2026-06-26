from __future__ import annotations

import math
import re
from collections import Counter

from paper2markdown.schemas.artifacts import ReferenceCandidate

TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9-]{2,}")
STOPWORDS = {"the", "and", "for", "with", "from", "that", "this", "study", "research", "using"}


def extract_reference_titles(markdown: str) -> list[str]:
    heading = re.search(r"^#{1,6}\s+References?\b", markdown, re.I | re.M)
    if not heading:
        return []
    tail = markdown[heading.end() :]
    terminator = re.search(
        r"^#{1,6}\s+(?:Appendix|Supplementary|Acknowledg|Funding|Conflicts)\b",
        tail,
        re.I | re.M,
    )
    block = tail[: terminator.start()] if terminator else tail
    list_pattern = re.compile(r"^\s*(?:\d+\.|\[\d+\]|\d+\)|[-*+]\s)")
    entries: list[str] = []
    current: list[str] = []
    for line in block.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if list_pattern.match(line):
            if current:
                entries.append(" ".join(current))
            current = [list_pattern.sub("", line).strip()]
        elif re.match(r"^[A-Z].{1,260}\((?:19|20)\d{2}[a-z]?\)", stripped):
            if current:
                entries.append(" ".join(current))
            current = [stripped]
        elif current:
            current.append(stripped)
    if current:
        entries.append(" ".join(current))

    titles: list[str] = []
    for entry in entries:
        quoted = re.search(r'"(.+?)"|“(.+?)”', entry)
        if quoted:
            title = quoted.group(1) or quoted.group(2)
        else:
            year = re.search(r"\((?:19|20)\d{2}[a-z]?\)", entry)
            if not year:
                continue
            after = entry[year.end() :].lstrip(" .,:;")
            source = re.search(r"\.\s+(?=(?:In\s+)?[A-Z]|\[[A-Za-z])", after)
            title = after[: source.start()] if source else after.split("[", 1)[0]
        title = re.sub(r"\s+", " ", title).strip(" .")
        if len(title) >= 8 and title.casefold() not in {item.casefold() for item in titles}:
            titles.append(title)
    return titles


def _vector(text: str) -> Counter[str]:
    return Counter(token.lower() for token in TOKEN_RE.findall(text) if token.lower() not in STOPWORDS)


def _cosine(left: Counter[str], right: Counter[str]) -> float:
    shared = set(left) & set(right)
    numerator = sum(left[key] * right[key] for key in shared)
    denominator = math.sqrt(sum(v * v for v in left.values())) * math.sqrt(sum(v * v for v in right.values()))
    return numerator / denominator if denominator else 0.0


def rank_reference_titles(source: str, titles: list[str], top_k: int) -> list[ReferenceCandidate]:
    source_vector = _vector(source)
    values = [ReferenceCandidate(title=title, similarity=_cosine(source_vector, _vector(title))) for title in titles]
    return sorted(values, key=lambda item: item.similarity, reverse=True)[:top_k]
