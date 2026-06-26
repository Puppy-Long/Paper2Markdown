from paper2markdown.schemas.artifacts import ArticleArtifact, Section, Subsection
from paper2markdown.services.export import export_markdown


def test_export_contains_summary() -> None:
    article = ArticleArtifact(
        title="Example",
        sections=[Section(section_id=1, section_title="Introduction")],
        subsections=[
            Subsection(
                parent_id=1,
                parent_title="Introduction",
                subsection_id=1,
                subsection_title="Background",
                content="Source text.",
                hierarchy_inferred="1.1",
                hierarchy_confidence=0.9,
                summary=["A factual statement."],
            )
        ],
    )
    result = export_markdown(article)
    assert result.startswith("# Example")
    assert "- A factual statement." in result
