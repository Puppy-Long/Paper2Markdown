from paper2markdown.services.parsing import clean_markdown, markdown_to_article


def test_markdown_is_cleaned_and_structured() -> None:
    source = """Noise
# Example Paper
Keywords: NLP; Markdown
# Introduction
This introduction contains enough material to be retained as a meaningful subsection for testing.
# Methods
The method uses a deterministic parser and a remote document extraction provider for the PDF.
# References
1. Ignored reference.
"""
    cleaned = clean_markdown(source)
    article = markdown_to_article(cleaned)
    assert article.title == "Example Paper"
    assert article.keywords == ["NLP", "Markdown"]
    assert [section.section_id for section in article.sections] == [1, 2]
    assert "Ignored reference" not in cleaned
