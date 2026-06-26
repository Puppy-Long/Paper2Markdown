from __future__ import annotations

import re

from paper2markdown.schemas.artifacts import ArticleArtifact, Section, Subsection

HEADER_RE = re.compile(r"(?m)^(#{1,6})\s+(.+?)\s*$")
SECTION_PATTERNS = {
    1: r"\b(introduction|background|literature review)\b",
    2: r"\b(method|methods|methodology|materials)\b",
    3: r"\b(result|results|findings)\b",
    4: r"\b(discussion|conclusion|conclusions)\b",
}
STOP_PATTERN = r"\b(reference|references|appendix|supplementary materials?)\b"


def clean_markdown(text: str) -> str:
    first_heading = re.search(r"(?m)^#\s+", text)
    if first_heading:
        text = text[first_heading.start() :]
    references = re.search(
        r"(?im)^#{1,6}\s*(?:\d+(?:\.\d+)*\s*)?references?\b.*$",
        text,
    )
    if references:
        text = text[: references.start()]
    lines: list[str] = []
    skip_table = False
    for line in text.splitlines():
        stripped = line.strip()
        if re.match(r"(?i)^table\s+\d+", stripped):
            skip_table = True
            continue
        if skip_table and (stripped.startswith("<") or not stripped):
            continue
        skip_table = False
        if re.match(r"!\[[^\]]*\]\([^)]+\)", stripped):
            continue
        lines.append(line)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def markdown_to_article(text: str) -> ArticleArtifact:
    headers = [
        (len(match.group(1)), match.group(2).strip(), match.start(), match.end())
        for match in HEADER_RE.finditer(text)
    ]
    title = headers[0][1] if headers else "Untitled"
    keyword_match = re.search(r"(?im)^keywords?\s*:\s*(.+)$", text)
    keywords = (
        [item.strip() for item in re.split(r"[;,，；]", keyword_match.group(1)) if item.strip()]
        if keyword_match
        else []
    )
    body = headers[1:] if headers and headers[0][1] == title else headers

    def section_id(heading: str) -> int | None:
        for identifier, pattern in SECTION_PATTERNS.items():
            if re.search(pattern, heading, flags=re.I):
                return identifier
        return None

    sections: dict[int, Section] = {}
    subsections: list[Subsection] = []
    counters: dict[int, int] = {}
    current_parent: int | None = None
    for index, (_, heading, _, end) in enumerate(body):
        if re.search(STOP_PATTERN, heading, flags=re.I):
            break
        next_start = body[index + 1][2] if index + 1 < len(body) else len(text)
        content = text[end:next_start].strip()
        found = section_id(heading)
        if found is not None:
            current_parent = found
            sections.setdefault(found, Section(section_id=found, section_title=heading))
        if current_parent is None or len(re.sub(r"\s+", " ", content)) < 40:
            continue
        counters[current_parent] = counters.get(current_parent, 0) + 1
        subsections.append(
            Subsection(
                parent_id=current_parent,
                parent_title=sections[current_parent].section_title,
                subsection_id=counters[current_parent],
                subsection_title=heading,
                content=content,
            )
        )

    if not subsections:
        body_text = text[headers[0][3] if headers else 0 :].strip()
        sections[1] = Section(section_id=1, section_title="Article")
        subsections.append(
            Subsection(
                parent_id=1,
                parent_title="Article",
                subsection_id=1,
                subsection_title="Content",
                content=body_text,
            )
        )
    return ArticleArtifact(
        title=title,
        keywords=keywords,
        sections=sorted(sections.values(), key=lambda item: item.section_id),
        subsections=subsections,
    )
