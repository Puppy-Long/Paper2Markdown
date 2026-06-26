from pathlib import Path

from paper2markdown.application import PipelineCredentials, PipelineRunner
from paper2markdown.config import Settings
from paper2markdown.schemas.artifacts import RelevantWork
from paper2markdown.schemas.run import RunState, RunStatus
from paper2markdown.storage import RunStore


def test_pipeline_writes_output_without_credentials(tmp_path: Path) -> None:
    settings = Settings(runtime_dir=tmp_path / "runtime")
    store = RunStore(settings.runs_dir)
    run_id = "abcdef123456"
    run_dir = store.create(RunStatus(run_id=run_id, pdf_name="paper.pdf"))
    pdf_path = run_dir / "input" / "paper.pdf"
    pdf_path.parent.mkdir()
    pdf_path.write_bytes(b"%PDF-1.4 test")

    runner = PipelineRunner(settings, store)

    def fake_parse(pdf_path, output_dir, token, log):
        output = output_dir / "full.md"
        output.parent.mkdir(parents=True)
        output.write_text(
            """# Example Paper
Keywords: NLP; parsing
# Introduction
This introduction contains enough factual material to be retained by the article structure parser.
# Methods
The method sends a PDF to a document parser and converts the returned Markdown into structured data.
# References
1. Example, A. (2020). A related document parsing method. Journal Name.
""",
            encoding="utf-8",
        )
        return output

    def fake_summary(article, api_key, progress_callback=None):
        if progress_callback:
            progress_callback(0, len(article.subsections))
        for subsection in article.subsections:
            subsection.hierarchy_inferred = f"{subsection.parent_id}.{subsection.subsection_id}"
            subsection.hierarchy_confidence = 0.9
            subsection.summary = [f"Summary of {subsection.subsection_title}."]
        if progress_callback:
            progress_callback(len(article.subsections), len(article.subsections))
        return article

    runner.mineru.parse = fake_parse
    runner.summarizer.run = fake_summary
    runner.comparison.extract_questions = lambda article, api_key, tag, work_id: {
        "schema_version": "1.0",
        "title": article.title,
        "tag": tag,
        "openalex_id": "Key" if tag == "Key" else work_id,
        "research_questions_count": 1,
        "research_questions": ["How is document parsing performed?"],
    }
    runner.comparison.extract_chains = lambda matched, lookup, api_key: []
    runner.semantic_search.search = lambda full, clean, title: []
    credentials = PipelineCredentials(
        mineru_token="secret-mineru-token",
        deepseek_api_key="secret-deepseek-key",
    )
    runner.run(run_id, pdf_path, credentials)

    status = store.load(run_id)
    assert status.state == RunState.completed
    assert (run_dir / "output.md").read_text(encoding="utf-8").startswith("# Example Paper")

    persisted = "\n".join(
        path.read_text(encoding="utf-8", errors="ignore")
        for path in run_dir.rglob("*")
        if path.is_file()
    )
    assert credentials.mineru_token not in persisted
    assert credentials.deepseek_api_key not in persisted


def test_pipeline_analyzes_retrieved_semantic_search_work(tmp_path: Path) -> None:
    settings = Settings(runtime_dir=tmp_path / "runtime", max_relevant_papers=1)
    store = RunStore(settings.runs_dir)
    run_id = "123456abcdef"
    run_dir = store.create(RunStatus(run_id=run_id, pdf_name="core.pdf"))
    pdf_path = run_dir / "input" / "core.pdf"
    pdf_path.parent.mkdir()
    pdf_path.write_bytes(b"%PDF-1.4 core")
    runner = PipelineRunner(settings, store)

    def fake_parse(path, output_dir, token, log):
        title = "Relevant Paper" if path.stem == "W1" else "Core Paper"
        output = output_dir / "full.md"
        output.parent.mkdir(parents=True)
        output.write_text(
            f"""# {title}
# Introduction
This article asks how document parsing improves structured Markdown output in research workflows.
# Methods
The study evaluates a document parser using structured academic documents and Markdown outputs.
# Results
Document parsing improves the completeness of structured Markdown output in the reported evaluation.
# References
1. Smith, A. (2020). Document parsing methods. Journal.
""",
            encoding="utf-8",
        )
        return output

    def fake_summary(article, api_key, progress_callback=None):
        if progress_callback:
            progress_callback(0, len(article.subsections))
        for subsection in article.subsections:
            subsection.hierarchy_inferred = f"{subsection.parent_id}.{subsection.subsection_id}"
            subsection.hierarchy_confidence = 0.9
            subsection.summary = [subsection.content]
        if progress_callback:
            progress_callback(len(article.subsections), len(article.subsections))
        return article

    def fake_download(work, directory):
        path = directory / "W1.pdf"
        path.parent.mkdir(parents=True)
        path.write_bytes(b"%PDF-1.4 relevant")
        work.pdf_path = str(path)
        work.retrieval_status = "retrieved"
        return path

    runner.mineru.parse = fake_parse
    runner.summarizer.run = fake_summary
    runner.semantic_search.search = lambda full, clean, title: [
        RelevantWork(title="Relevant Paper", tag="Cited", openalex_id="W1")
    ]
    runner.downloader.download = fake_download
    runner.comparison.extract_questions = lambda article, key, tag, work_id: {
        "title": article.title,
        "tag": tag,
        "openalex_id": "Key" if tag == "Key" else work_id,
        "research_questions": ["How does document parsing improve structured Markdown output?"],
    }
    runner.comparison.extract_chains = lambda matched, lookup, key: [
        {
            "research_question_id": 1,
            "research_question": "How does document parsing improve structured Markdown output?",
            "research_chains": [
                {
                    "title": "Core Paper",
                    "tag": "Key",
                    "design": "Cross-sectional",
                    "participants": [],
                    "variables": [],
                    "data_analytic_strategies": [],
                    "results": "Structured output improved.",
                    "discussion": "The parser retained document structure.",
                },
                {
                    "title": "Relevant Paper",
                    "tag": "Relevant",
                    "openalex_id": "W1",
                    "design": "Cross-sectional",
                    "participants": [],
                    "variables": [],
                    "data_analytic_strategies": [],
                    "results": "Structured output improved.",
                    "discussion": "The findings were comparable.",
                },
            ],
        }
    ]

    runner.run(
        run_id,
        pdf_path,
        PipelineCredentials(mineru_token="token", deepseek_api_key="key"),
    )
    status = store.load(run_id)
    output = (run_dir / "output.md").read_text(encoding="utf-8")
    assert status.state == RunState.completed
    assert status.relevant_research.retrieved_articles[0].work_id == "W1"
    assert status.comparison.articles[0].distillation.percent == 100
    assert "## Comparison" in output
    assert "Relevant Paper" in output
