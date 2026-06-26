from paper2markdown.config import Settings
from paper2markdown.providers.openalex import OpenAlexProvider
from paper2markdown.services.retrieval.semantic import SemanticSearchService


def test_semantic_search_uses_citations_and_related_works() -> None:
    provider = OpenAlexProvider(Settings())
    provider.search_work = lambda title: {
        "id": "https://openalex.org/W1",
        "display_name": title,
        "abstract_inverted_index": {"document": [0], "parsing": [1]},
        "locations": [],
    }
    provider.related_works = lambda title, excluded, limit: [
        provider.format_work(
            {"id": "https://openalex.org/W2", "display_name": "Related empirical paper"},
            tag="Related",
        )
    ]
    service = SemanticSearchService(Settings(reference_top_k=5), provider)
    works = service.search(
        """# Core paper
# References
1. Smith, A. (2020). Document parsing methods. Journal.
""",
        "Document parsing methods and structured output.",
        "Core paper",
    )
    assert [work.openalex_id for work in works] == ["W1", "W2"]


def test_semantic_search_selects_top_ten_cited_and_ten_related() -> None:
    settings = Settings(reference_top_k=50, related_work_limit=50)
    provider = OpenAlexProvider(settings)
    cited_calls: list[str] = []
    related_limits: list[int] = []

    def search_work(title: str):
        cited_calls.append(title)
        index = int(title.rsplit(" ", 1)[-1])
        return {
            "id": f"https://openalex.org/C{index}",
            "display_name": title,
            "locations": [],
        }

    provider.search_work = search_work

    def related_works(title, excluded, limit):
        related_limits.append(limit)
        return [
            provider.format_work(
                {
                    "id": f"https://openalex.org/R{index}",
                    "display_name": f"Related empirical article {index}",
                },
                tag="Related",
            )
            for index in range(15)
        ]

    provider.related_works = related_works
    references = "\n".join(
        f"{index}. Smith, A. (2020). Cited empirical article {index}. Journal."
        for index in range(15)
    )
    works = SemanticSearchService(settings, provider).search(
        f"# Core\n# References\n{references}",
        "Cited empirical document research article methods results",
        "Core",
    )
    assert len([work for work in works if work.tag == "Cited"]) == 10
    assert len([work for work in works if work.tag == "Related"]) == 10
    assert len(cited_calls) == 10
    assert related_limits == [30]
