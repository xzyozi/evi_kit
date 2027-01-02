"""シナリオ実行結果（RunResult / StepResult）のテキスト出力と問題箇所抽出。

- 画像バイナリ・DOM 全体・DB 接続情報は含めず、画像パスと状態・備考のみを扱う。
- ファイル出力はすべて UTF-8（BOM なし）・LF とする。
"""

import json
from pathlib import Path
from typing import Any

from .runner import RunResult

_MISSING_SHOT_MARKER = "撮影されませんでした:"


def _has_missing_shots(note: str) -> bool:
    return _MISSING_SHOT_MARKER in note


def _overall_status(result: RunResult) -> str:
    if result.aborted:
        return "aborted"
    if result.cleanup_ok is False or any(s.status != "done" for s in result.steps):
        return "failed"
    if any(s.mode_used == "manual(fallback)" for s in result.steps):
        return "fallback"
    if any(_has_missing_shots(s.note) for s in result.steps):
        return "incomplete"
    return "done"


def _escape_cell(text: str) -> str:
    return " ".join(text.splitlines()).replace("|", r"\|")


def result_to_dict(result: RunResult) -> dict[str, Any]:
    """RunResult を JSON 直列化可能な辞書へ変換する（画像ファイルは読まない）。"""
    return {
        "case": result.case,
        "status": _overall_status(result),
        "aborted": result.aborted,
        "cleanup_ok": result.cleanup_ok,
        "cleanup_error": result.cleanup_error,
        "steps": [
            {
                "no": s.no,
                "mode_used": s.mode_used,
                "status": s.status,
                "images": {heading: str(path) for heading, path in s.images.items()},
                "note": s.note,
            }
            for s in result.steps
        ],
    }


def format_markdown(result: RunResult) -> str:
    """RunResult から記録用 Markdown（記録.md 相当）を生成する。"""
    status = _overall_status(result)
    cleanup = "対象外" if result.cleanup_ok is None else ("成功" if result.cleanup_ok else "失敗")
    lines = [
        f"# 実行結果 No.{result.case}",
        "",
        f"- 状態: {status}",
        f"- 中断: {'あり' if result.aborted else 'なし'}",
        f"- 後片付け: {cleanup}",
    ]
    if result.cleanup_error:
        lines.append(f"- 後片付けエラー: {result.cleanup_error}")
    lines.extend(
        [
            "",
            "| 手順 | 実行モード | 状態 | 画像パス | 備考 |",
            "| :--- | :--------- | :--- | :------- | :--- |",
        ]
    )
    for s in result.steps:
        images = ", ".join(f"{heading}: {path}" for heading, path in s.images.items())
        row = [
            str(s.no),
            _escape_cell(s.mode_used),
            _escape_cell(s.status),
            _escape_cell(images),
            _escape_cell(s.note),
        ]
        lines.append(f"| {' | '.join(row)} |")
    return "\n".join(lines) + "\n"


def format_issues_text(result: RunResult) -> str:
    """失敗・手動フォールバック・中断・後片付け失敗のみを短いテキストに抽出する。"""
    items: list[str] = []
    if result.aborted:
        items.append("- 中断: KeyboardInterrupt により中断されました")
    if result.cleanup_ok is False:
        detail = f": {result.cleanup_error}" if result.cleanup_error else ""
        items.append(f"- 後片付け失敗{detail}")
    for s in result.steps:
        if s.status != "done" or s.mode_used == "manual(fallback)" or _has_missing_shots(s.note):
            note = f" — {' '.join(s.note.splitlines())}" if s.note else ""
            items.append(f"- 手順{s.no} ({s.mode_used} / {s.status}){note}")
    if not items:
        return f"No.{result.case}: 問題なし\n"
    return "\n".join([f"No.{result.case}: 要確認 {len(items)} 件", *items]) + "\n"


def write_report(result: RunResult, out_dir: str | Path) -> dict[str, Path]:
    """result.json・記録.md・issues.txt を UTF-8（BOM なし）・LF で書き出す。"""
    target = Path(out_dir)
    target.mkdir(parents=True, exist_ok=True)
    paths = {
        "json": target / "result.json",
        "markdown": target / "記録.md",
        "issues": target / "issues.txt",
    }
    payload = json.dumps(result_to_dict(result), ensure_ascii=False, indent=2) + "\n"
    paths["json"].write_text(payload, encoding="utf-8", newline="\n")
    paths["markdown"].write_text(format_markdown(result), encoding="utf-8", newline="\n")
    paths["issues"].write_text(format_issues_text(result), encoding="utf-8", newline="\n")
    return paths
