from paper2markdown.services.comparison import ComparisonService


class FakeProvider:
    pass


def test_research_questions_are_matched_by_threshold() -> None:
    service = ComparisonService(FakeProvider(), threshold=0.2)
    core = {
        "title": "Core",
        "tag": "Key",
        "openalex_id": "Key",
        "research_questions": ["How does document parsing improve markdown quality?"],
    }
    relevant = [
        {
            "title": "Relevant",
            "tag": "Relevant",
            "openalex_id": "W1",
            "research_questions": ["Does document parsing improve structured markdown output?"],
        }
    ]
    matched = service.match_questions(core, relevant)
    assert matched[1]["research_questions_count"] == 1
    assert matched[1]["research_questions_match"][0]["matched_key_research_question_ids"] == [1]
