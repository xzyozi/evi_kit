"""evikit パッケージの基本動作テスト。"""

from collections.abc import Callable
from pathlib import Path

import pytest

import evikit
from evikit.cli import main
from evikit.db import DbError, check_select
from evikit.probe import summarize
from evikit.runner import run
from evikit.scenario import Scenario, Step


def test_version_defined() -> None:
    assert evikit.__version__ == "0.1.0"


def test_cli_help_returns_zero() -> None:
    assert main([]) == 0


def test_check_select_allows_select_and_with() -> None:
    assert check_select("  SELECT 1; ") == "SELECT 1"
    assert check_select("WITH t AS (SELECT 1) SELECT * FROM t") == "WITH t AS (SELECT 1) SELECT * FROM t"


def test_check_select_rejects_non_select_or_multiple() -> None:
    with pytest.raises(DbError):
        check_select("DELETE FROM users")
    with pytest.raises(DbError):
        check_select("SELECT 1; SELECT 2")


def test_summarize_counts() -> None:
    snap = {
        "counts": {"elements": 10, "canvas": 1, "svg": 2, "iframe": 0, "shadow_roots": 0},
        "interactive": [
            {"text": "保存", "aria": ""},
            {"text": "", "aria": ""},
        ],
    }
    msg = summarize(snap)
    assert "要素 10 個" in msg
    assert "操作できる要素 2 個（文字または aria あり 1）" in msg


def test_runner_executes_auto_step_with_mock_adapter(tmp_path: Path) -> None:
    class DummyAdapter:
        def __init__(self) -> None:
            self.performed: list[int] = []
            self.shots: list[Path] = []
            self.went_home = False

        def perform(self, step: Step, capture: Callable[[int], None] | None = None) -> None:
            self.performed.append(step.no)

        def wait_user(self, step: Step, prompt: str, with_shot: bool) -> str:
            return "next"

        def screenshot(self, path: Path) -> None:
            path.write_bytes(b"png")
            self.shots.append(path)

        def go_home(self) -> None:
            self.went_home = True

    adapter = DummyAdapter()
    scenario = Scenario(
        case=1,
        steps=[Step(no=1, mode="auto", shots=["【手順1】確認"])],
        uses_edit_mode=True,
    )
    res = run(scenario, adapter, tmp_path, log=lambda _: None)

    assert adapter.performed == [1]
    assert adapter.went_home is True
    assert res.cleanup_ok is True
    assert len(res.steps) == 1
    assert res.steps[0].status == "done"
    assert "【手順1】確認" in res.images_by_heading()
