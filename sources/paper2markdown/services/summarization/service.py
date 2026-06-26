from __future__ import annotations

from collections.abc import Callable

from paper2markdown.providers.deepseek import DeepSeekProvider
from paper2markdown.schemas.artifacts import ArticleArtifact

HIERARCHY_PROMPT = r"""
You are a scientific system for document analysis.

Your task is to analyze an academic article represented as a standard JSON object.
Specifically, deduce the hierarchy position of each subsection relative to the entire
article based on numbering patterns and semantic relationships according to
"parent_id", "parent_title", "subsection_id", and "subsection_title".

Input:
{
  "title": str,
  "sections": [{"section_id": int, "section_title": str}],
  "subsections": [
    {
      "parent_id": int,
      "parent_title": str,
      "subsection_id": int,
      "subsection_title": str
    }
  ]
}

Notes:
1. "sections" are constrained to Introduction, Methods, Results, and Discussion,
   but source headings may use different wording such as Background.
2. The source hierarchy may be incorrect because the article is automatically parsed
   from PDF; all subsections may appear at the second level even if the original
   document used deeper nesting.

Return only JSON:
{
  "subsections": [
    {
      "parent_id": int,
      "subsection_id": int,
      "hierarchy_inferred": str,
      "hierarchy_confidence": float
    }
  ]
}

"hierarchy_inferred" is the deduced hierarchy position, such as "1", "2.1", or
"3.1.1". "hierarchy_confidence" is in [0, 1]. Preserve every supplied subsection.
"""

SUMMARY_PROMPT = r"""
You are a scientific system for document analysis.

Your task is to analyze an academic article represented as a standard JSON object.
Specifically, concisely generate factual summaries of each subsection according to
"content".

Requirements:
1. Represent each piece of important information as a separate statement.
2. Retain all important information.
3. If a Discussion subsection discusses limitations, set "limitations_containing" = true.
4. Retain technical terminology.
5. Avoid irrelevant concepts.
6. Avoid external interpretation.

Input:
{
  "title": str,
  "keywords": [str],
  "sections": [{"section_id": int, "section_title": str}],
  "target_subsections": [
    {
      "parent_id": int,
      "parent_title": str,
      "subsection_id": int,
      "subsection_title": str,
      "content": str,
      "hierarchy_inferred": str,
      "hierarchy_confidence": float
    }
  ]
}

Return only JSON:
{
  "subsections": [
    {
      "parent_id": int,
      "subsection_id": int,
      "limitations_containing": bool,
      "summary": [str]
    }
  ]
}

Preserve every supplied target subsection.
"""


class SummarizationService:
    def __init__(self, provider: DeepSeekProvider) -> None:
        self.provider = provider

    def run(
        self,
        article: ArticleArtifact,
        api_key: str,
        progress_callback: Callable[[int, int], None] | None = None,
    ) -> ArticleArtifact:
        hierarchy_payload = {
            "title": article.title,
            "sections": [item.model_dump() for item in article.sections],
            "subsections": [
                {
                    "parent_id": item.parent_id,
                    "parent_title": item.parent_title,
                    "subsection_id": item.subsection_id,
                    "subsection_title": item.subsection_title,
                }
                for item in article.subsections
            ],
        }
        hierarchy = self.provider.complete_json(api_key, HIERARCHY_PROMPT, hierarchy_payload)
        lookup = {
            (item["parent_id"], item["subsection_id"]): item
            for item in hierarchy.get("subsections", [])
        }
        for subsection in article.subsections:
            inferred = lookup.get((subsection.parent_id, subsection.subsection_id), {})
            subsection.hierarchy_inferred = inferred.get(
                "hierarchy_inferred",
                f"{subsection.parent_id}.{subsection.subsection_id}",
            )
            subsection.hierarchy_confidence = float(inferred.get("hierarchy_confidence", 0.5))

        summary_lookup: dict[tuple[int, int], dict] = {}
        parent_ids = sorted({item.parent_id for item in article.subsections})
        total = len(article.subsections)
        completed = 0
        if progress_callback:
            progress_callback(0, total)
        for parent_id in parent_ids:
            batch = [item for item in article.subsections if item.parent_id == parent_id]
            summary = self.provider.complete_json(
                api_key,
                SUMMARY_PROMPT,
                {
                    "title": article.title,
                    "keywords": article.keywords,
                    "sections": [item.model_dump() for item in article.sections],
                    "target_subsections": [item.model_dump() for item in batch],
                },
            )
            summary_lookup.update(
                {
                    (item["parent_id"], item["subsection_id"]): item
                    for item in summary.get("subsections", [])
                }
            )
            for _ in batch:
                completed += 1
                if progress_callback:
                    progress_callback(completed, total)
        for subsection in article.subsections:
            result = summary_lookup.get((subsection.parent_id, subsection.subsection_id), {})
            subsection.limitations_containing = bool(result.get("limitations_containing", False))
            subsection.summary = [str(item).strip() for item in result.get("summary", []) if str(item).strip()]
            if not subsection.summary:
                subsection.summary = [subsection.content[:500].strip()]
        return article
