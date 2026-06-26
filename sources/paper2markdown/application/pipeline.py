from __future__ import annotations

import traceback
from dataclasses import dataclass
from pathlib import Path
from re import sub

from paper2markdown.config import Settings
from paper2markdown.providers import (
    DeepSeekProvider,
    MinerUProvider,
    OpenAlexProvider,
    UnpaywallProvider,
)
from paper2markdown.schemas.artifacts import ArticleArtifact, RelevantWork
from paper2markdown.schemas.run import (
    ComparisonArticleStatus,
    RelevantArticleStatus,
    RunState,
    StageName,
    StageProgress,
    StageStatus,
)
from paper2markdown.services.comparison import ComparisonService
from paper2markdown.services.export import export_markdown
from paper2markdown.services.parsing import clean_markdown, markdown_to_article
from paper2markdown.services.retrieval import PdfDownloadService, SemanticSearchService
from paper2markdown.services.summarization import SummarizationService
from paper2markdown.storage import ArtifactStore, RunStore


@dataclass(slots=True)
class PipelineCredentials:
    mineru_token: str
    deepseek_api_key: str


class PipelineRunner:
    def __init__(self, settings: Settings, run_store: RunStore) -> None:
        self.settings = settings
        self.run_store = run_store
        self.artifacts = ArtifactStore()
        self.mineru = MinerUProvider(settings)
        deepseek = DeepSeekProvider(settings)
        self.summarizer = SummarizationService(deepseek)
        self.comparison = ComparisonService(deepseek, settings.comparison_threshold)
        self.semantic_search = SemanticSearchService(settings, OpenAlexProvider(settings))
        self.downloader = PdfDownloadService(settings, UnpaywallProvider(settings))

    def run(self, run_id: str, pdf_path: Path, credentials: PipelineCredentials) -> None:
        run_dir = self.run_store.run_dir(run_id)
        artifacts_dir = run_dir / "artifacts"
        log_path = run_dir / "logs" / "pipeline.log"

        def log(message: str) -> None:
            log_path.parent.mkdir(parents=True, exist_ok=True)
            with log_path.open("a", encoding="utf-8") as handle:
                handle.write(message.rstrip() + "\n")

        try:
            self.run_store.update(run_id, lambda status: setattr(status, "state", RunState.running))
            raw_markdown, core_article = self._parse_article(
                run_id,
                pdf_path,
                artifacts_dir / "core",
                credentials.mineru_token,
                log,
                core=True,
            )
            core_article = self._summarize_core(
                run_id,
                core_article,
                artifacts_dir / "core",
                credentials.deepseek_api_key,
            )
            core_questions = self.comparison.extract_questions(
                core_article,
                credentials.deepseek_api_key,
                "Key",
                "core",
            )
            self.artifacts.write_json(artifacts_dir / "core" / "research_questions.json", core_questions)
            self.run_store.set_stage(
                run_id,
                StageName.distillation,
                StageStatus.completed,
                100,
                "Core research questions extracted.",
            )

            works = self._semantic_search(
                run_id,
                raw_markdown,
                (artifacts_dir / "core" / "clean.md").read_text(encoding="utf-8"),
                core_article.title,
                artifacts_dir,
                log,
            )
            relevant_questions: list[dict] = []
            article_lookup: dict[str, ArticleArtifact] = {core_article.title: core_article}
            retrieved_works = self._retrieve_and_analyze(
                run_id,
                works,
                artifacts_dir,
                credentials,
                relevant_questions,
                article_lookup,
                log,
            )

            self._set_reconstruction(
                run_id,
                StageStatus.running,
                0,
                "Matching research questions",
            )
            matched = self.comparison.match_questions(core_questions, relevant_questions)
            self.artifacts.write_json(artifacts_dir / "research_questions_matched.json", matched)
            self._set_reconstruction(
                run_id,
                StageStatus.running,
                50,
                "Extracting research chains",
            )
            chains = self.comparison.extract_chains(
                matched,
                article_lookup,
                credentials.deepseek_api_key,
            )
            self.artifacts.write_json(artifacts_dir / "research_chains.json", chains)

            self.run_store.set_stage(
                run_id,
                StageName.export,
                StageStatus.running,
                50,
                "Rendering summary and comparison Markdown.",
            )
            output = export_markdown(core_article, works, chains)
            self.artifacts.write_text(run_dir / "output.md", output)
            self.run_store.set_stage(
                run_id,
                StageName.export,
                StageStatus.completed,
                100,
                "Markdown ready.",
            )

            def complete(status) -> None:
                status.state = RunState.completed
                status.output_url = f"/api/runs/{run_id}/output"
                status.comparison.reconstruction = StageProgress(
                    status=StageStatus.completed,
                    percent=100,
                    message="Completed",
                )

            self.run_store.update(run_id, complete)
        except Exception as exc:
            log(traceback.format_exc())
            self.run_store.fail(run_id, "pipeline", str(exc))

    def _parse_article(
        self,
        run_id: str,
        pdf_path: Path,
        directory: Path,
        token: str,
        log,
        *,
        core: bool,
        work_id: str = "",
    ) -> tuple[str, ArticleArtifact]:
        if core:
            self.run_store.set_stage(
                run_id,
                StageName.parsing,
                StageStatus.running,
                0,
                "Parsing",
            )
        else:
            self._set_article_stage(
                run_id,
                work_id,
                "parsing",
                StageStatus.running,
                0,
                "Parsing",
            )
        full_path = self.mineru.parse(pdf_path, directory / "parsed", token, log)
        raw = full_path.read_text(encoding="utf-8", errors="replace")
        if core:
            self.run_store.set_stage(
                run_id,
                StageName.parsing,
                StageStatus.running,
                80,
                "Cleaning",
            )
        else:
            self._set_article_stage(
                run_id,
                work_id,
                "parsing",
                StageStatus.running,
                80,
                "Cleaning",
            )
        cleaned = clean_markdown(raw)
        if core:
            self.run_store.set_stage(
                run_id,
                StageName.parsing,
                StageStatus.running,
                90,
                "Structuring",
            )
        else:
            self._set_article_stage(
                run_id,
                work_id,
                "parsing",
                StageStatus.running,
                90,
                "Structuring",
            )
        article = markdown_to_article(cleaned)
        self.artifacts.write_text(directory / "full.md", raw)
        self.artifacts.write_text(directory / "clean.md", cleaned)
        self.artifacts.write_model(directory / "structured.json", article)
        if core:
            self.run_store.set_stage(
                run_id,
                StageName.parsing,
                StageStatus.completed,
                100,
                "Completed",
            )
            self.run_store.set_stage(
                run_id,
                StageName.structuring,
                StageStatus.completed,
                100,
                "Article structure created.",
            )
        else:
            self._set_article_stage(
                run_id,
                work_id,
                "parsing",
                StageStatus.completed,
                100,
                "Completed",
            )
        return raw, article

    def _summarize_core(
        self,
        run_id: str,
        article: ArticleArtifact,
        directory: Path,
        api_key: str,
    ) -> ArticleArtifact:
        self.run_store.set_stage(
            run_id,
            StageName.summarization,
            StageStatus.running,
            0,
            "Inferring hierarchy",
        )

        def progress(completed: int, total: int) -> None:
            percent = 40 if total == 0 else 40 + round(60 * completed / total)
            self.run_store.set_stage(
                run_id,
                StageName.summarization,
                StageStatus.running,
                min(100, percent),
                f"Summarizing ({completed}/{total})",
            )

        article = self.summarizer.run(article, api_key, progress)
        self.artifacts.write_model(directory / "summarized.json", article)
        self.run_store.set_stage(
            run_id,
            StageName.summarization,
            StageStatus.completed,
            100,
            "Completed",
        )
        self.run_store.set_stage(
            run_id,
            StageName.distillation,
            StageStatus.running,
            50,
            "Extracting core research questions.",
        )
        return article

    def _semantic_search(
        self,
        run_id: str,
        full_markdown: str,
        clean_markdown_text: str,
        title: str,
        artifacts_dir: Path,
        log,
    ) -> list[RelevantWork]:
        self.run_store.set_stage(
            run_id,
            StageName.search,
            StageStatus.running,
            0,
            "Ranking relevant articles",
        )
        try:
            works = self.semantic_search.search(full_markdown, clean_markdown_text, title)
        except Exception as exc:
            log(f"Semantic search failed: {exc}")
            self.run_store.update(
                run_id,
                lambda status: status.warnings.append(f"Semantic search failed: {exc}"),
            )
            works = []
        self.artifacts.write_json(
            artifacts_dir / "relevant_works.json",
            [work.model_dump() for work in works],
        )

        def update(status) -> None:
            status.relevant_research.message = (
                f"{len(works)} relevant articles are identified."
            )
            status.relevant_research.articles = [
                RelevantArticleStatus(
                    title=work.title,
                    work_id=self._work_id(work),
                    citation=self._citation(work),
                )
                for work in works
            ]

        self.run_store.update(run_id, update)
        self.run_store.set_stage(
            run_id,
            StageName.search,
            StageStatus.running,
            50,
            f"Retrieving (0/{len(works)})",
        )
        return works

    def _retrieve_and_analyze(
        self,
        run_id: str,
        works: list[RelevantWork],
        artifacts_dir: Path,
        credentials: PipelineCredentials,
        relevant_questions: list[dict],
        article_lookup: dict[str, ArticleArtifact],
        log,
    ) -> list[RelevantWork]:
        retrieved: list[RelevantWork] = []
        total = max(len(works), 1)
        for index, work in enumerate(works, start=1):
            work_id = self._work_id(work)
            if len(retrieved) >= self.settings.max_relevant_papers:
                work.retrieval_status = "skipped"
                self._set_retrieval_status(run_id, work)
                continue
            pdf = self.downloader.download(work, artifacts_dir / "relevant_pdfs")
            self._set_retrieval_status(run_id, work)
            self.run_store.set_stage(
                run_id,
                StageName.search,
                StageStatus.running,
                min(100, 50 + round(50 * index / total)),
                f"Retrieving ({index}/{total})",
            )
            if pdf is None:
                continue
            retrieved.append(work)
            self._add_comparison_article(run_id, work)
            directory = artifacts_dir / "relevant" / work_id.lower()
            try:
                _, article = self._parse_article(
                    run_id,
                    pdf,
                    directory,
                    credentials.mineru_token,
                    log,
                    core=False,
                    work_id=work_id,
                )
                self._set_article_stage(
                    run_id,
                    work_id,
                    "summarization",
                    StageStatus.running,
                    0,
                    "Inferring hierarchy",
                )

                def progress(
                    completed: int,
                    subsection_total: int,
                    current_work_id: str = work_id,
                ) -> None:
                    percent = (
                        40
                        if subsection_total == 0
                        else 40 + round(60 * completed / subsection_total)
                    )
                    self._set_article_stage(
                        run_id,
                        current_work_id,
                        "summarization",
                        StageStatus.running,
                        min(100, percent),
                        f"Summarizing ({completed}/{subsection_total})",
                    )

                article = self.summarizer.run(
                    article,
                    credentials.deepseek_api_key,
                    progress,
                )
                self.artifacts.write_model(directory / "summarized.json", article)
                self._set_article_stage(
                    run_id,
                    work_id,
                    "summarization",
                    StageStatus.completed,
                    100,
                    "Completed",
                )
                self._set_article_stage(
                    run_id,
                    work_id,
                    "distillation",
                    StageStatus.running,
                    0,
                    "Extracting research questions",
                )
                questions = self.comparison.extract_questions(
                    article,
                    credentials.deepseek_api_key,
                    "Relevant",
                    work_id,
                )
                self.artifacts.write_json(directory / "research_questions.json", questions)
                relevant_questions.append(questions)
                article_lookup[article.title] = article
                self._set_article_stage(
                    run_id,
                    work_id,
                    "distillation",
                    StageStatus.completed,
                    100,
                    "Completed",
                )
            except Exception as exc:
                self.run_store.update(
                    run_id,
                    lambda status, message=str(exc): status.warnings.append(
                        f"Similar article analysis failed for {work.title}: {message}"
                    ),
                )
                for stage in ("parsing", "summarization", "distillation"):
                    self._set_article_stage(
                        run_id,
                        work_id,
                        stage,
                        StageStatus.failed,
                        100,
                        str(exc),
                    )
        self.artifacts.write_json(
            artifacts_dir / "relevant_works.json",
            [work.model_dump() for work in works],
        )

        def finish(status) -> None:
            status.relevant_research.downloads_complete = True
            status.relevant_research.retrieved_articles = [
                RelevantArticleStatus(
                    title=work.title,
                    work_id=self._work_id(work),
                    retrieval_status="retrieved",
                    citation=self._citation(work),
                )
                for work in retrieved
            ]
            status.relevant_research.message = (
                f"{len(retrieved)} relevant articles are successfully retrieved."
            )

        self.run_store.update(run_id, finish)
        self.run_store.set_stage(
            run_id,
            StageName.search,
            StageStatus.completed,
            100,
            "Completed",
        )
        return retrieved

    def _add_comparison_article(self, run_id: str, work: RelevantWork) -> None:
        self.run_store.update(
            run_id,
            lambda status: status.comparison.articles.append(
                ComparisonArticleStatus(work_id=self._work_id(work), title=work.title)
            ),
        )

    def _set_retrieval_status(self, run_id: str, work: RelevantWork) -> None:
        def update(status) -> None:
            for article in status.relevant_research.articles:
                if article.work_id == self._work_id(work):
                    article.retrieval_status = work.retrieval_status
                    break

        self.run_store.update(run_id, update)

    def _set_article_stage(
        self,
        run_id: str,
        work_id: str,
        stage: str,
        stage_status: StageStatus,
        percent: int,
        message: str,
    ) -> None:
        def update(status) -> None:
            for article in status.comparison.articles:
                if article.work_id == work_id:
                    setattr(
                        article,
                        stage,
                        StageProgress(
                            status=stage_status,
                            percent=percent,
                            message=message,
                        ),
                    )
                    return

        self.run_store.update(run_id, update)

    def _set_reconstruction(
        self,
        run_id: str,
        stage_status: StageStatus,
        percent: int,
        message: str,
    ) -> None:
        self.run_store.update(
            run_id,
            lambda status: setattr(
                status.comparison,
                "reconstruction",
                StageProgress(status=stage_status, percent=percent, message=message),
            ),
        )

    @staticmethod
    def _work_id(work: RelevantWork) -> str:
        if work.openalex_id:
            return work.openalex_id
        slug = sub(r"[^A-Za-z0-9]+", "-", work.title).strip("-").upper()[:36]
        return slug or "WORK"

    @staticmethod
    def _citation(work: RelevantWork) -> str:
        if not work.authors and not work.publication_year:
            return ""
        author = work.authors[0].split()[-1] if work.authors else "Unknown"
        if len(work.authors) > 1:
            author = f"{author} et al."
        year = str(work.publication_year) if work.publication_year else "n.d."
        return f"({author}, {year})"
