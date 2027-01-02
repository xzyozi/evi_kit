"""evikit パッケージの基本動作・ユニットテスト。"""

from collections.abc import Callable
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from typing import Any

import pytest

import evikit
from evikit.cli import main
from evikit.db import DbError, check_select, query_rows, read_config
from evikit.probe import run_probe, summarize
from evikit.runner import StepError, run, safe_name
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


def test_read_config_supports_db_and_postgresql_sections(tmp_path: Path) -> None:
    ini_db = tmp_path / "db.ini"
    ini_db.write_text(
        "[db]\nhost = localhost\ndbname = app\nuser = reader\npassword = secret%pass\nschema = custom\n",
        encoding="utf-8",
    )
    cfg = read_config(ini_db)
    assert cfg == {
        "host": "localhost",
        "port": "5432",
        "dbname": "app",
        "user": "reader",
        "password": "secret%pass",
        "schema": "custom",
    }

    ini_pg = tmp_path / "pg.ini"
    ini_pg.write_text(
        "[postgresql]\nhost = db.local\nport = 15432\ndatabase = legacy\nuser = u\npassword = p\n",
        encoding="utf-8",
    )
    cfg_pg = read_config(ini_pg)
    assert cfg_pg["dbname"] == "legacy"
    assert cfg_pg["port"] == "15432"
    assert cfg_pg["schema"] == "public"


def test_read_config_errors(tmp_path: Path) -> None:
    with pytest.raises(DbError, match="接続情報がありません"):
        read_config(tmp_path / "missing.ini")

    bad_section = tmp_path / "bad_section.ini"
    bad_section.write_text("[other]\nhost = a\n", encoding="utf-8")
    with pytest.raises(DbError, match="セクションがありません"):
        read_config(bad_section)

    missing_key = tmp_path / "missing_key.ini"
    missing_key.write_text("[db]\nhost = a\n", encoding="utf-8")
    with pytest.raises(DbError, match="項目がありません"):
        read_config(missing_key)


def test_query_rows_executes_readonly_and_rolls_back(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ini = tmp_path / "db.ini"
    ini.write_text(
        "[db]\nhost = localhost\ndbname = app\nuser = reader\npassword = pw\n",
        encoding="utf-8",
    )

    state: dict[str, Any] = {"readonly": None, "autocommit": None, "rolled_back": False, "closed": False}

    class FakeCursor:
        description = [("id",), ("name",)]

        def __enter__(self) -> "FakeCursor":
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def execute(self, sql: str) -> None:
            state["sql"] = sql

        def fetchall(self) -> list[tuple[Any, ...]]:
            return [(1, "Alice  "), (2, None)]

    class FakeConn:
        def set_session(self, readonly: bool, autocommit: bool) -> None:
            state["readonly"] = readonly
            state["autocommit"] = autocommit

        def cursor(self) -> FakeCursor:
            return FakeCursor()

        def rollback(self) -> None:
            state["rolled_back"] = True

        def close(self) -> None:
            state["closed"] = True

    class FakePsycopg2Error(Exception):
        pass

    fake_psycopg2 = SimpleNamespace(
        Error=FakePsycopg2Error,
        connect=lambda **kwargs: FakeConn(),
    )
    monkeypatch.setitem(sys.modules, "psycopg2", fake_psycopg2)

    rows = query_rows("SELECT id, name FROM users;", path=ini)
    assert rows == [{"id": "1", "name": "Alice"}, {"id": "2", "name": ""}]
    assert state["readonly"] is True
    assert state["autocommit"] is False
    assert state["rolled_back"] is True
    assert state["closed"] is True


def test_summarize_and_run_probe(tmp_path: Path) -> None:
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

    class FakeBrowser:
        def evaluate(self, expression: str) -> Any:
            if "documentElement.outerHTML" in expression:
                return "<html><body>ok</body></html>"
            return snap

        def screenshot(self, path: Path) -> None:
            path.write_bytes(b"png")

    class FakeProbeAdapter:
        def __init__(self) -> None:
            self.browser = FakeBrowser()
            self.calls = 0

        def wait_user(self, step: Step, prompt: str, with_shot: bool) -> str:
            self.calls += 1
            return "shot" if self.calls == 1 else "next"

    logs: list[str] = []
    saved = run_probe(FakeProbeAdapter(), tmp_path / "probe_out", log=logs.append)
    assert len(saved) == 1
    assert saved[0].name == "state_01.png"
    assert (tmp_path / "probe_out" / "state_01.html").read_text(encoding="utf-8") == "<html><body>ok</body></html>"
    assert json.loads((tmp_path / "probe_out" / "state_01.json").read_text(encoding="utf-8")) == snap
    assert len(logs) == 1


def test_safe_name() -> None:
    assert safe_name("【手順1】 保存/確認") == "【手順1】_保存_確認"
    assert safe_name("///") == "shot"


def test_runner_auto_capture_and_retry_fallback(tmp_path: Path) -> None:
    class FallbackAdapter:
        def __init__(self) -> None:
            self.attempts: list[int] = []
            self.went_home = False

        def perform(self, step: Step, capture: Callable[[int], None] | None = None) -> None:
            self.attempts.append(step.no)
            if step.no == 1:
                assert capture is not None
                capture(0)
                return
            raise StepError("要素が見つかりません")

        def wait_user(self, step: Step, prompt: str, with_shot: bool) -> str:
            return "shot" if with_shot else "next"

        def screenshot(self, path: Path) -> None:
            path.write_bytes(b"png")

        def go_home(self) -> None:
            self.went_home = True

    adapter = FallbackAdapter()
    scenario = Scenario(
        case=2,
        steps=[
            Step(no=1, mode="auto", shots=["【手順1】途中", "【手順1】完了"]),
            Step(no=2, mode="auto", shots=["【手順2】手動"]),
        ],
        uses_edit_mode=True,
    )
    logs: list[str] = []
    res = run(scenario, adapter, tmp_path, max_retry=1, log=logs.append)

    assert adapter.attempts == [1, 2, 2]
    assert adapter.went_home is True
    assert res.cleanup_ok is True
    assert res.steps[0].mode_used == "auto"
    assert set(res.steps[0].images.keys()) == {"【手順1】途中", "【手順1】完了"}
    assert res.steps[1].mode_used == "manual(fallback)"
    assert "02_step2_fail.png" in res.steps[1].note
    assert "【手順2】手動" in res.steps[1].images


def test_runner_manual_skip_and_abort_cleanup_failure(tmp_path: Path) -> None:
    class AbortAdapter:
        def perform(self, step: Step, capture: Callable[[int], None] | None = None) -> None:
            raise KeyboardInterrupt

        def wait_user(self, step: Step, prompt: str, with_shot: bool) -> str:
            return "next"

        def screenshot(self, path: Path) -> None:
            path.write_bytes(b"png")

        def go_home(self) -> None:
            raise RuntimeError("home failed")

    scenario = Scenario(
        case=3,
        steps=[
            Step(no=1, mode="manual", shots=["【手順1】A", "【手順1】B"]),
            Step(no=2, mode="auto", shots=["【手順2】C"]),
        ],
        uses_edit_mode=True,
    )
    logs: list[str] = []
    res = run(scenario, AbortAdapter(), tmp_path, log=logs.append)

    assert res.aborted is True
    assert res.cleanup_ok is False
    assert "RuntimeError: home failed" in res.cleanup_error
    assert len(res.steps) == 1
    assert "撮影されませんでした" in res.steps[0].note


def test_check_select_edge_cases() -> None:
    for invalid in ("", "   ", ";", "DELETE FROM users"):
        with pytest.raises(DbError):
            check_select(invalid)

    assert check_select("SELECT(1)") == "SELECT(1)"
    assert check_select("-- comment\nSELECT 1") == "-- comment\nSELECT 1"
    assert check_select("/* header */ WITH x AS (SELECT 1) SELECT * FROM x") == (
        "/* header */ WITH x AS (SELECT 1) SELECT * FROM x"
    )


def test_read_config_rejects_invalid_schema(tmp_path: Path) -> None:
    bad_schema = tmp_path / "bad_schema.ini"
    bad_schema.write_text(
        "[db]\nhost = localhost\ndbname = app\nuser = reader\npassword = pw\nschema = public -c statement_timeout=0\n",
        encoding="utf-8",
    )
    with pytest.raises(DbError, match="schema"):
        read_config(bad_schema)


def test_query_rows_returns_empty_when_description_is_none(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ini = tmp_path / "db.ini"
    ini.write_text(
        "[db]\nhost = localhost\ndbname = app\nuser = reader\npassword = pw\n",
        encoding="utf-8",
    )

    class EmptyCursor:
        description = None

        def __enter__(self) -> "EmptyCursor":
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def execute(self, sql: str) -> None:
            return None

    class EmptyConn:
        def set_session(self, readonly: bool, autocommit: bool) -> None:
            return None

        def cursor(self) -> EmptyCursor:
            return EmptyCursor()

        def rollback(self) -> None:
            return None

        def close(self) -> None:
            return None

    fake_psycopg2 = SimpleNamespace(Error=RuntimeError, connect=lambda **kwargs: EmptyConn())
    monkeypatch.setitem(sys.modules, "psycopg2", fake_psycopg2)

    assert query_rows("SELECT 1", path=ini) == []


def test_runner_rejects_negative_max_retry(tmp_path: Path) -> None:
    class DummyAdapter:
        def perform(self, step: Step, capture: Callable[[int], None] | None = None) -> None:
            return None

        def wait_user(self, step: Step, prompt: str, with_shot: bool) -> str:
            return "next"

        def screenshot(self, path: Path) -> None:
            return None

        def go_home(self) -> None:
            return None

    with pytest.raises(ValueError, match="max_retry"):
        run(Scenario(case=1, steps=[Step(no=1, mode="auto")]), DummyAdapter(), tmp_path, max_retry=-1)


def test_runner_clears_captured_images_on_retry_and_fallback(tmp_path: Path) -> None:
    class FlakyCaptureAdapter:
        def __init__(self) -> None:
            self.calls = 0

        def perform(self, step: Step, capture: Callable[[int], None] | None = None) -> None:
            self.calls += 1
            assert capture is not None
            capture(0)
            raise StepError("失敗")

        def wait_user(self, step: Step, prompt: str, with_shot: bool) -> str:
            return "next"

        def screenshot(self, path: Path) -> None:
            path.write_bytes(b"png")

        def go_home(self) -> None:
            return None

    scenario = Scenario(case=4, steps=[Step(no=1, mode="auto", shots=["【手順1】画面"])])
    res = run(scenario, FlakyCaptureAdapter(), tmp_path, max_retry=1, log=lambda _: None)

    assert res.steps[0].mode_used == "manual(fallback)"
    assert res.steps[0].images == {}
    assert "撮影されませんでした" in res.steps[0].note
