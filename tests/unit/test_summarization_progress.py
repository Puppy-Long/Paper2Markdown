from paper2markdown.schemas.artifacts import ArticleArtifact, Section, Subsection
from paper2markdown.services.summarization import SummarizationService


class FakeProvider:
    def complete_json(self, api_key, prompt, payload):
        targets = payload.get("target_subsections")
        if targets is None:
            return {
                "subsections": [
                    {
                        "parent_id": item["parent_id"],
                        "subsection_id": item["subsection_id"],
                        "hierarchy_inferred": f"{item['parent_id']}.{item['subsection_id']}",
                        "hierarchy_confidence": 0.9,
                    }
                    for item in payload["subsections"]
                ]
            }
        return {
            "subsections": [
                {
                    "parent_id": item["parent_id"],
                    "subsection_id": item["subsection_id"],
                    "limitations_containing": False,
                    "summary": ["Summary"],
                }
                for item in targets
            ]
        }


def test_summarization_reports_completed_subsections() -> None:
    article = ArticleArtifact(
        title="Paper",
        sections=[Section(section_id=1, section_title="Introduction")],
        subsections=[
            Subsection(
                parent_id=1,
                parent_title="Introduction",
                subsection_id=index,
                subsection_title=f"Part {index}",
                content="Long enough source content for summarization.",
            )
            for index in range(1, 4)
        ],
    )
    progress: list[tuple[int, int]] = []
    SummarizationService(FakeProvider()).run(
        article,
        "key",
        lambda completed, total: progress.append((completed, total)),
    )
    assert progress == [(0, 3), (1, 3), (2, 3), (3, 3)]
