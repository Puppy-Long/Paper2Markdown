from __future__ import annotations

import shutil
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from paper2markdown.api.models import CreateRunResponse
from paper2markdown.application import PipelineCredentials, PipelineRunner
from paper2markdown.config import Settings, get_settings
from paper2markdown.schemas.run import RunStatus
from paper2markdown.storage import RunStore


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    frontend_dir = Path(__file__).resolve().parents[3] / "frontend"
    run_store = RunStore(settings.runs_dir)
    runner = PipelineRunner(settings, run_store)
    executor = ThreadPoolExecutor(
        max_workers=settings.pipeline_concurrency,
        thread_name_prefix="paper2markdown",
    )
    app = FastAPI(title=settings.app_name, version=settings.version)
    app.state.settings = settings
    app.state.run_store = run_store
    app.state.executor = executor
    app.mount("/static", StaticFiles(directory=frontend_dir), name="static")

    @app.get("/", response_class=HTMLResponse)
    def index() -> HTMLResponse:
        return HTMLResponse((frontend_dir / "index.html").read_text(encoding="utf-8"))

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "version": settings.version}

    @app.get("/api/config")
    def config() -> dict[str, str | float | int]:
        return {
            "comparison_threshold": settings.comparison_threshold,
            "reference_top_k": settings.reference_top_k,
            "related_work_limit": settings.related_work_limit,
            "max_relevant_papers": settings.max_relevant_papers,
        }

    @app.post("/api/runs", response_model=CreateRunResponse, status_code=202)
    def create_run(
        file: UploadFile = File(...),
        mineru_token: str = Form(...),
        deepseek_api_key: str = Form(...),
    ) -> CreateRunResponse:
        filename = Path(file.filename or "").name
        if not filename.lower().endswith(".pdf"):
            raise HTTPException(status_code=400, detail="Please upload a PDF file.")
        if not mineru_token.strip() or not deepseek_api_key.strip():
            raise HTTPException(status_code=400, detail="MinerU token and DeepSeek API key are required.")

        run_id = uuid.uuid4().hex[:12]
        status = RunStatus(run_id=run_id, pdf_name=filename)
        status.comparison.threshold = settings.comparison_threshold
        run_dir = run_store.create(status)
        input_dir = run_dir / "input"
        input_dir.mkdir()
        pdf_path = input_dir / filename
        limit = settings.max_upload_mb * 1024 * 1024
        written = 0
        try:
            with pdf_path.open("wb") as target:
                while chunk := file.file.read(1024 * 1024):
                    written += len(chunk)
                    if written > limit:
                        raise HTTPException(status_code=413, detail=f"PDF exceeds {settings.max_upload_mb} MB.")
                    target.write(chunk)
        except Exception:
            shutil.rmtree(run_dir, ignore_errors=True)
            raise

        credentials = PipelineCredentials(
            mineru_token=mineru_token,
            deepseek_api_key=deepseek_api_key,
        )
        executor.submit(runner.run, run_id, pdf_path, credentials)
        return CreateRunResponse(
            run_id=run_id,
            status_url=f"/api/runs/{run_id}/status",
            pdf_url=f"/api/runs/{run_id}/pdf",
            output_url=f"/api/runs/{run_id}/output",
        )

    @app.get("/api/runs/{run_id}/status", response_model=RunStatus)
    def read_status(run_id: str) -> RunStatus:
        try:
            return run_store.load(run_id)
        except (ValueError, FileNotFoundError):
            raise HTTPException(status_code=404, detail="Run not found.") from None

    @app.get("/api/runs/{run_id}/pdf")
    def read_pdf(run_id: str) -> FileResponse:
        try:
            pdfs = list((run_store.run_dir(run_id) / "input").glob("*.pdf"))
        except ValueError:
            pdfs = []
        if not pdfs:
            raise HTTPException(status_code=404, detail="PDF not found.")
        return FileResponse(pdfs[0], media_type="application/pdf", content_disposition_type="inline")

    @app.get("/api/runs/{run_id}/output")
    def read_output(run_id: str) -> PlainTextResponse:
        try:
            path = run_store.run_dir(run_id) / "output.md"
        except ValueError:
            raise HTTPException(status_code=404, detail="Run not found.") from None
        if not path.exists():
            raise HTTPException(status_code=404, detail="Markdown is not ready.")
        return PlainTextResponse(path.read_text(encoding="utf-8"), media_type="text/markdown")

    return app


app = create_app()
