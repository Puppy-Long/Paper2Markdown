from __future__ import annotations

import re
from typing import Any

from paper2markdown.schemas.artifacts import ArticleArtifact, RelevantWork


def _text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        return "; ".join(_text(item) for item in value if _text(item))
    if isinstance(value, dict):
        return "; ".join(f"{key}: {_text(item)}" for key, item in value.items())
    return str(value).strip()


def _cell(value: object) -> str:
    return _text(value).replace("|", "\\|").replace("\n", "<br>")


def _rows(chain: dict[str, Any], work_label: str) -> list[str]:
    participants = chain.get("participants") or [{}]
    variables = chain.get("variables") or [{}]
    strategies = chain.get("data_analytic_strategies") or [{}]
    count = max(len(participants), len(variables), len(strategies))
    rows: list[str] = []
    for index in range(count):
        participant = participants[index] if index < len(participants) else {}
        variable = variables[index] if index < len(variables) else {}
        strategy = strategies[index] if index < len(strategies) else {}
        row = [
            work_label if index == 0 else "",
            chain.get("design", "") if index == 0 else "",
            participant.get("wave", ""),
            participant.get("sample_size", ""),
            participant.get("sex", ""),
            participant.get("age", ""),
            variable.get("type", ""),
            variable.get("name", ""),
            variable.get("report", ""),
            variable.get("measurement", ""),
            strategy.get("approach", ""),
            strategy.get("criteria", ""),
        ]
        rows.append("| " + " | ".join(_cell(item) for item in row) + " |")
    return rows


def _compared_titles(chains: list[dict[str, Any]]) -> set[str]:
    return {
        re.sub(r"\s+", " ", chain.get("title", "")).strip().casefold()
        for item in chains
        for chain in item.get("research_chains", [])
        if chain.get("tag") == "Relevant"
    }


def _normal_heading(value: str) -> str:
    value = re.sub(r"^\s*\d+(?:\.\d+)*\.?\s+", "", value or "")
    return re.sub(r"\s+", " ", value).strip().casefold()


def _work_id(work: RelevantWork) -> str:
    if work.openalex_id:
        return work.openalex_id
    slug = re.sub(r"[^A-Za-z0-9]+", "-", work.title).strip("-").upper()[:36]
    return slug or "WORK"


def _citation_from_work(work: RelevantWork) -> str:
    if not work.authors and not work.publication_year:
        return ""
    author = work.authors[0].split()[-1] if work.authors else "Unknown"
    if len(work.authors) > 1:
        author = f"{author} et al."
    year = str(work.publication_year) if work.publication_year else "n.d."
    return f"({author}, {year})"


def _work_maps(works: list[RelevantWork]) -> tuple[dict[str, RelevantWork], dict[str, RelevantWork]]:
    by_id = {_work_id(work): work for work in works}
    by_title = {re.sub(r"\s+", " ", work.title).strip().casefold(): work for work in works}
    return by_id, by_title


def _chain_work_label(chain: dict[str, Any], by_id: dict[str, RelevantWork], by_title: dict[str, RelevantWork]) -> str:
    if chain.get("tag") == "Key":
        return "Key document"
    work = by_id.get(str(chain.get("openalex_id", ""))) or by_title.get(
        re.sub(r"\s+", " ", str(chain.get("title", ""))).strip().casefold()
    )
    if work:
        return _citation_from_work(work) or work.title
    return str(chain.get("title", "Untitled"))


def _title_with_citation(title: str, citation: str) -> str:
    return f"{title} {citation}".strip() if citation else title


def export_markdown(
    article: ArticleArtifact,
    relevant_works: list[RelevantWork] | None = None,
    research_chains: list[dict[str, Any]] | None = None,
) -> str:
    relevant_works = relevant_works or []
    research_chains = research_chains or []
    lines = [f"# {article.title}", ""]
    if article.keywords:
        lines.extend([f"**Keywords:** {', '.join(article.keywords)}", ""])
    lines.extend(["## Summary", ""])
    rendered: set[int] = set()
    rendered_titles: set[str] = set()
    for subsection in article.subsections:
        parent_key = _normal_heading(subsection.parent_title)
        if subsection.parent_id not in rendered and parent_key not in rendered_titles:
            lines.extend([f"### {subsection.parent_title}", ""])
            rendered.add(subsection.parent_id)
            rendered_titles.add(parent_key)
        depth = min(6, 3 + max(1, (subsection.hierarchy_inferred or "").count(".") + 1))
        if _normal_heading(subsection.subsection_title) != parent_key:
            lines.extend([f"{'#' * depth} {subsection.subsection_title}", ""])
        lines.extend(f"- {statement}" for statement in subsection.summary)
        lines.append("")

    lines.extend(["## Comparison", ""])
    by_id, by_title = _work_maps(relevant_works)
    if not research_chains:
        lines.extend(["No matched research chains were produced.", ""])
    for item in research_chains:
        lines.extend(
            [
                f"### Research Question {item.get('research_question_id')}: "
                f"{item.get('research_question', '')}",
                "",
                "| Works | Design | Participants |||| Variables |||| Data Analytic Strategies ||",
                "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
                "|  |  | Wave | Sample Size | Sex | Age | Type | Name | Report | Measurement | Analysis | Criteria |",
            ]
        )
        for chain in item.get("research_chains", []):
            lines.extend(_rows(chain, _chain_work_label(chain, by_id, by_title)))
        lines.extend(["", "#### Results and Discussion"])
        for chain in item.get("research_chains", []):
            chain_label = _chain_work_label(chain, by_id, by_title)
            label = _title_with_citation(
                str(chain.get("title", "Untitled")),
                chain_label if chain.get("tag") != "Key" and chain_label.startswith("(") else "",
            )
            lines.append(f"- *{label}*")
            lines.append(f"  - **Results:** {_text(chain.get('results')) or 'Unknown'}")
            lines.append(f"  - **Discussion:** {_text(chain.get('discussion')) or 'Unknown'}")
        lines.append("")

    lines.extend(["## Relevant Research", ""])
    compared = _compared_titles(research_chains)
    remaining = [
        work
        for work in relevant_works
        if re.sub(r"\s+", " ", work.title).strip().casefold() not in compared
    ]
    if not remaining:
        lines.append("No remaining relevant research records found.")
    else:
        for index, work in enumerate(remaining, start=1):
            lines.append(f"{index}. {_title_with_citation(work.title, _citation_from_work(work))}")
    return "\n".join(lines).rstrip() + "\n"
