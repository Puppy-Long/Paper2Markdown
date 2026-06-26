from __future__ import annotations

import math
import re
from collections import Counter
from typing import Any

from paper2markdown.providers.deepseek import DeepSeekProvider
from paper2markdown.schemas.artifacts import ArticleArtifact

QUESTION_PROMPT = """Extract explicit or strongly implied research questions, aims,
objectives, and directional hypotheses from this academic article summary. Return only
JSON: {"research_questions":[str]}. Prefer the final Introduction subsections and
current-study/aim/hypothesis headings. Preserve populations, constructs and directions.
Do not add outside interpretation and remove duplicates."""

CHAIN_PROMPT = """Extract one research chain supported by the supplied article summary
for the target research question. Return only JSON with:
{"design":str,"participants":[{"wave":str,"sample_size":str,"sex":str,"age":str,
"attrition":str}],"variables":[{"type":str,"name":str,"report":str,
"measurement":str}],"data_analytic_strategies":[{"approach":str,"criteria":str}],
"results":str,"discussion":str}. Use "Unknown" for missing values. Do not infer from
general knowledge."""

TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9-]{2,}")
STOPWORDS = {
    "the", "and", "for", "with", "from", "that", "this", "study", "research",
    "question", "questions", "examine", "investigate", "were", "their",
}


def _tokens(text: str) -> Counter[str]:
    return Counter(
        token.lower()
        for token in TOKEN_RE.findall(text or "")
        if token.lower() not in STOPWORDS
    )


def _cosine(left: str, right: str) -> float:
    left_vector, right_vector = _tokens(left), _tokens(right)
    if not left_vector or not right_vector:
        return 0.0
    shared = set(left_vector) & set(right_vector)
    numerator = sum(left_vector[key] * right_vector[key] for key in shared)
    denominator = math.sqrt(sum(v * v for v in left_vector.values())) * math.sqrt(
        sum(v * v for v in right_vector.values())
    )
    return numerator / denominator if denominator else 0.0


def compare_question_text(question: str, candidates: list[str]) -> list[tuple[str, float]]:
    return sorted(
        [(candidate, _cosine(question, candidate)) for candidate in candidates],
        key=lambda item: item[1],
        reverse=True,
    )


class ComparisonService:
    def __init__(self, provider: DeepSeekProvider, threshold: float) -> None:
        self.provider = provider
        self.threshold = threshold

    def extract_questions(
        self,
        article: ArticleArtifact,
        api_key: str,
        tag: str,
        work_id: str,
    ) -> dict[str, Any]:
        result = self.provider.complete_json(
            api_key,
            QUESTION_PROMPT,
            {
                "title": article.title,
                "keywords": article.keywords,
                "sections": [item.model_dump() for item in article.sections],
                "subsections": [item.model_dump() for item in article.subsections],
            },
        )
        questions = [
            str(question).strip()
            for question in result.get("research_questions", [])
            if str(question).strip()
        ]
        return {
            "schema_version": "1.0",
            "title": article.title,
            "tag": tag,
            "openalex_id": work_id if tag == "Relevant" else "Key",
            "research_questions_count": len(questions),
            "research_questions": list(dict.fromkeys(questions)),
        }

    def match_questions(
        self,
        core: dict[str, Any],
        relevant: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        key_questions = core.get("research_questions", [])
        output = [
            {
                **core,
                "research_questions_match": [
                    {
                        "research_question": question,
                        "matched_key_research_question_ids": [index + 1],
                        "max_similarity": 1.0,
                    }
                    for index, question in enumerate(key_questions)
                ],
            }
        ]
        for article in relevant:
            retained: list[str] = []
            matches: list[dict[str, Any]] = []
            for question in article.get("research_questions", []):
                similarities = [_cosine(question, key) for key in key_questions]
                if not similarities:
                    continue
                best_index, score = max(enumerate(similarities), key=lambda item: item[1])
                if score < self.threshold:
                    continue
                retained.append(question)
                matches.append(
                    {
                        "research_question": question,
                        "matched_key_research_question_ids": [best_index + 1],
                        "matched_key_research_questions": [key_questions[best_index]],
                        "max_similarity": round(score, 6),
                        "similarities": [
                            {
                                "key_research_question_id": index + 1,
                                "key_research_question": key,
                                "similarity": round(value, 6),
                            }
                            for index, (key, value) in enumerate(zip(key_questions, similarities))
                        ],
                        "similarity_backend": "token-cosine",
                    }
                )
            output.append(
                {
                    **article,
                    "research_questions": retained,
                    "research_questions_count": len(retained),
                    "research_questions_match": matches,
                }
            )
        return output

    def extract_chains(
        self,
        matched_articles: list[dict[str, Any]],
        article_lookup: dict[str, ArticleArtifact],
        api_key: str,
    ) -> list[dict[str, Any]]:
        if not matched_articles:
            return []
        core = matched_articles[0]
        outputs: list[dict[str, Any]] = []
        for key_index, key_question in enumerate(core.get("research_questions", []), start=1):
            chains: list[dict[str, Any]] = []
            core_article = article_lookup[core["title"]]
            chains.append(
                self._extract_chain(core_article, key_question, "Key", "core", api_key)
            )
            for article in matched_articles[1:]:
                source = article_lookup.get(article.get("title", ""))
                if source is None:
                    continue
                for match in article.get("research_questions_match", []):
                    if key_index not in match.get("matched_key_research_question_ids", []):
                        continue
                    chains.append(
                        self._extract_chain(
                            source,
                            match.get("research_question", ""),
                            "Relevant",
                            article.get("openalex_id", ""),
                            api_key,
                        )
                    )
            outputs.append(
                {
                    "schema_version": "1.0",
                    "research_question_id": key_index,
                    "research_question": key_question,
                    "research_chains": chains,
                }
            )
        return outputs

    def _extract_chain(
        self,
        article: ArticleArtifact,
        question: str,
        tag: str,
        work_id: str,
        api_key: str,
    ) -> dict[str, Any]:
        result = self.provider.complete_json(
            api_key,
            CHAIN_PROMPT,
            {
                "target_research_question": question,
                "article": article.model_dump(),
            },
        )
        result.update(
            {
                "title": article.title,
                "tag": tag,
                "openalex_id": work_id,
                "source_research_question": question,
            }
        )
        return result
