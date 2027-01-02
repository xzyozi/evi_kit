"""evikit.report のユニットテスト。"""

import json
from pathlib import Path

from evikit.report import format_issues_text, format_markdown, result_to_dict, write_report
from evikit.runner import RunResult, StepResult


def test_result_to_dict_serializes_paths_without_reading_images(tmp_path: Path) -> None:
    nonexistent_image = tmp_path / "does_not_exist.png"
    result = RunResult(
        case=10,
        steps=[
            StepResult(no=1, mode_used="auto", status="done", images={"【手順1】確認": nonexistent_image}),
        ],
        cleanup_ok=True,
    )

    data = result_to_dict(result)

    assert data == {
        "case": 10,
        "status": "done",
        "aborted": False,
        "cleanup_ok": True,
        "cleanup_error": "",
        "steps": [
            {
                "no": 1,
                "mode_used": "auto",
                "status": "done",
                "images": {"【手順1】確認": str(nonexistent_image)},
                "note": "",
            }
        ],
    }


def test_overall_status_and_issues_for_clean_run() -> None:
    result = RunResult(
        case=1,
        steps=[StepResult(no=1, mode_used="auto", status="done")],
        cleanup_ok=None,
    )

    assert result_to_dict(result)["status"] == "done"
    assert format_issues_text(result) == "No.1: 問題なし\n"
    md = format_markdown(result)
    assert "# 実行結果 No.1" in md
    assert "- 後片付け: 対象外" in md


def test_fallback_step_is_reported_without_failing_normal_steps(tmp_path: Path) -> None:
    img = tmp_path / "02_shot.png"
    result = RunResult(
        case=2,
        steps=[
            StepResult(no=1, mode_used="auto", status="done"),
            StepResult(
                no=2,
                mode_used="manual(fallback)",
                status="done",
                images={"【手順2】画面": img},
                note="自動失敗: 要素なし | 再試行終了\n手動実施",
            ),
        ],
        cleanup_ok=True,
    )

    assert result_to_dict(result)["status"] == "fallback"
    md = format_markdown(result)
    assert r"要素なし \| 再試行終了 手動実施" in md
    issues = format_issues_text(result)
    assert "要確認 1 件" in issues
    assert "手順2 (manual(fallback) / done)" in issues
    assert "手順1" not in issues


def test_aborted_failed_and_cleanup_error_extracted() -> None:
    result = RunResult(
        case=3,
        steps=[StepResult(no=1, mode_used="auto", status="failed", note="エラー")],
        cleanup_ok=False,
        cleanup_error="RuntimeError: home failed",
        aborted=True,
    )

    assert result_to_dict(result)["status"] == "aborted"
    issues = format_issues_text(result)
    assert "要確認 3 件" in issues
    assert "中断:" in issues
    assert "後片付け失敗: RuntimeError: home failed" in issues
    assert "手順1 (auto / failed) — エラー" in issues


def test_failed_step_sets_overall_status_failed() -> None:
    result = RunResult(
        case=4,
        steps=[StepResult(no=1, mode_used="manual", status="failed", note="ng")],
    )

    assert result_to_dict(result)["status"] == "failed"


def test_write_report_writes_utf8_no_bom_lf(tmp_path: Path) -> None:
    result = RunResult(
        case=5,
        steps=[
            StepResult(
                no=1,
                mode_used="manual(fallback)",
                status="done",
                images={"【手順1】確認": tmp_path / "01_check.png"},
                note="手動切替",
            )
        ],
        cleanup_ok=True,
    )

    out_dir = tmp_path / "report"
    paths = write_report(result, out_dir)

    assert set(paths.keys()) == {"json", "markdown", "issues"}
    assert paths["json"].name == "result.json"
    assert paths["markdown"].name == "記録.md"
    assert paths["issues"].name == "issues.txt"

    for path in paths.values():
        raw = path.read_bytes()
        assert not raw.startswith(b"\xef\xbb\xbf")
        assert b"\r" not in raw
        assert raw.endswith(b"\n")

    parsed = json.loads(paths["json"].read_text(encoding="utf-8"))
    assert parsed["case"] == 5
    assert parsed["status"] == "fallback"


def test_manual_missing_shot_sets_incomplete_and_is_extracted() -> None:
    result = RunResult(
        case=6,
        steps=[
            StepResult(
                no=1,
                mode_used="manual",
                status="done",
                note="撮影されませんでした: ['【手順1】確認']",
            )
        ],
    )

    assert result_to_dict(result)["status"] == "incomplete"
    issues = format_issues_text(result)
    assert "要確認 1 件" in issues
    assert "手順1 (manual / done)" in issues
    assert "撮影されませんでした" in issues
