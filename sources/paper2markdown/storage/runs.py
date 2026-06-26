from __future__ import annotations

import re
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from paper2markdown.schemas.run import RunError, RunState, RunStatus, StageName, StageProgress, StageStatus

RUN_ID_PATTERN = re.compile(r"^[a-f0-9]{12}$")


class RunStore:
    def __init__(self, runs_dir: Path) -> None:
        self.runs_dir = runs_dir.resolve()
        self.runs_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()

    def run_dir(self, run_id: str) -> Path:
        if not RUN_ID_PATTERN.fullmatch(run_id):
            raise ValueError("Invalid run id.")
        target = (self.runs_dir / run_id).resolve()
        if self.runs_dir not in target.parents:
            raise ValueError("Run path escapes runtime directory.")
        return target

    def status_path(self, run_id: str) -> Path:
        return self.run_dir(run_id) / "status.json"

    def create(self, status: RunStatus) -> Path:
        run_dir = self.run_dir(status.run_id)
        run_dir.mkdir(parents=True, exist_ok=False)
        self.save(status)
        return run_dir

    def load(self, run_id: str) -> RunStatus:
        return RunStatus.model_validate_json(self.status_path(run_id).read_text(encoding="utf-8"))

    def save(self, status: RunStatus) -> None:
        with self._lock:
            status.updated_at = datetime.now(timezone.utc)
            path = self.status_path(status.run_id)
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary = path.with_suffix(".json.tmp")
            temporary.write_text(status.model_dump_json(indent=2), encoding="utf-8")
            temporary.replace(path)

    def update(self, run_id: str, mutate: Callable[[RunStatus], None]) -> RunStatus:
        with self._lock:
            status = self.load(run_id)
            mutate(status)
            self.save(status)
            return status

    def set_stage(
        self,
        run_id: str,
        stage: StageName,
        stage_status: StageStatus,
        percent: int,
        message: str,
    ) -> RunStatus:
        return self.update(
            run_id,
            lambda status: status.stages.__setitem__(
                stage,
                StageProgress(status=stage_status, percent=percent, message=message),
            ),
        )

    def fail(self, run_id: str, stage: str, message: str) -> RunStatus:
        def mutate(status: RunStatus) -> None:
            status.state = RunState.failed
            status.errors.append(RunError(stage=stage, message=message))
            for name, progress in status.stages.items():
                if progress.status == StageStatus.running:
                    status.stages[name] = StageProgress(
                        status=StageStatus.failed,
                        percent=100,
                        message=message,
                    )
            if status.comparison.reconstruction.status == StageStatus.running:
                status.comparison.reconstruction = StageProgress(
                    status=StageStatus.failed,
                    percent=100,
                    message=message,
                )

        return self.update(run_id, mutate)
