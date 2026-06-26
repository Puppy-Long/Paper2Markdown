from paper2markdown.schemas.run import RunStatus, StageName, StageStatus
from paper2markdown.storage import RunStore


def test_run_status_round_trip(tmp_path) -> None:
    store = RunStore(tmp_path / "runs")
    store.create(RunStatus(run_id="abcdef123456", pdf_name="paper.pdf"))
    store.set_stage("abcdef123456", StageName.parsing, StageStatus.running, 25, "Working")
    status = store.load("abcdef123456")
    assert status.stages[StageName.parsing].percent == 25
