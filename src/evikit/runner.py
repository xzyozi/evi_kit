"""シナリオの実行。手順ごとに自動（auto）と手動（manual）を切り替える。

- 自動の手順が失敗したら、再試行（既定2回）し、だめなら手動に切り替えて続行する。
- 編集モードのシナリオは、終了時（正常・失敗・中断）に必ず go_home（「ホームに戻る」）を実行する。
- ブラウザの操作は Adapter に任せる（browser.py）。ここは流れだけを持つ。
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
import re
from typing import Protocol

from .scenario import Scenario, Step


class StepError(RuntimeError):
    """自動の手順が失敗した。"""


class Adapter(Protocol):
    def perform(
        self, step: Step, capture: Callable[[int], None] | None = None
    ) -> None: ...  # 自動の手順を実行する。失敗は StepError。capture(i) で、途中で i 番目の見出しの画面を撮れる
    def wait_user(self, step: Step, prompt: str, with_shot: bool) -> str: ...  # "shot"（撮影の合図）または "next"
    def screenshot(self, path: Path) -> None: ...
    def go_home(self) -> None: ...


@dataclass
class StepResult:
    no: int
    mode_used: str  # auto / manual / manual(fallback)
    status: str  # done / failed
    images: dict[str, Path] = field(default_factory=dict)  # 見出し → 画像
    note: str = ""


@dataclass
class RunResult:
    case: int
    steps: list[StepResult] = field(default_factory=list)
    cleanup_ok: bool | None = None
    cleanup_error: str = ""
    aborted: bool = False

    def images_by_heading(self, scenario: Scenario | None = None) -> dict[str, Path]:
        out: dict[str, Path] = {}
        for r in self.steps:
            out.update(r.images)
        return out


def safe_name(text: str) -> str:
    return re.sub(r'[\\/:*?"<>|\s]+', "_", text).strip("_")[:80] or "shot"


def run(
    scenario: Scenario,
    adapter: Adapter,
    evidence_dir: Path,
    max_retry: int = 2,
    log: Callable[[str], None] = print,
) -> RunResult:
    if max_retry < 0:
        raise ValueError("max_retry は 0 以上を指定してください")
    result = RunResult(case=scenario.case)
    case_dir = Path(evidence_dir) / f"No.{scenario.case}"
    case_dir.mkdir(parents=True, exist_ok=True)
    try:
        for step in scenario.steps:
            result.steps.append(_run_step(step, adapter, case_dir, max_retry, log))
    except KeyboardInterrupt:
        result.aborted = True
        log("中断されました。後片付けを実行します。")
    finally:
        if scenario.uses_edit_mode and scenario.cleanup == "go_home":
            try:
                adapter.go_home()
                result.cleanup_ok = True
            except Exception as e:  # 失敗しても、結果に残して人へ知らせる（排他が残るおそれ）
                result.cleanup_ok = False
                result.cleanup_error = f"{type(e).__name__}: {e}"
                log("警告: 「ホームに戻る」に失敗しました。排他が残っている可能性があります。")
    return result


def _image_path(step: Step, case_dir: Path, heading: str | None = None, suffix: str = "") -> Path:
    base = safe_name(heading or f"step{step.no}")
    return case_dir / f"{step.no:02d}_{base}{suffix}.png"


def _run_step(step: Step, adapter: Adapter, case_dir: Path, max_retry: int, log: Callable[[str], None]) -> StepResult:
    res = StepResult(no=step.no, mode_used=step.mode, status="done")
    if step.mode == "auto":
        last_error = ""
        captured: set[int] = set()

        def capture(i: int) -> None:
            """手順の途中で撮る（例: 選択画面で、選んだ内容が分かる状態で「表示」を押す前）。"""
            if 0 <= i < len(step.shots):
                path = _image_path(step, case_dir, step.shots[i])
                adapter.screenshot(path)
                res.images[step.shots[i]] = path
                captured.add(i)

        for attempt in range(1 + max_retry):
            captured.clear()
            res.images.clear()
            try:
                adapter.perform(step, capture)
                last_error = ""
                break
            except StepError as e:
                captured.clear()
                res.images.clear()
                last_error = str(e)
                log(f"手順{step.no}: 自動の実行に失敗（{attempt + 1}回目）: {e}")
        if last_error:
            # 失敗した画面を証跡として残し、手動に切り替える
            fail_path = _image_path(step, case_dir, suffix="_fail")
            try:
                adapter.screenshot(fail_path)
                res.note = f"自動の実行に失敗: {last_error}（証跡: {fail_path.name}）"
            except Exception:
                res.note = f"自動の実行に失敗: {last_error}"
            res.mode_used = "manual(fallback)"
            _manual(step, adapter, case_dir, res, log, prompt=f"この手順を手動で行ってください: {step.note or step.do}")
            return res
        for i, heading in enumerate(step.shots):
            if i in captured:
                continue
            path = _image_path(step, case_dir, heading)
            adapter.screenshot(path)
            res.images[heading] = path
        return res
    _manual(step, adapter, case_dir, res, log, prompt=step.note or f"手順{step.no}を手動で行ってください")
    return res


def _manual(
    step: Step, adapter: Adapter, case_dir: Path, res: StepResult, log: Callable[[str], None], prompt: str
) -> None:
    """人が操作する。見出しごとに撮影の合図（shot）を待つ。合図が next なら、残りの撮影は行わない。"""
    if not step.shots:
        adapter.wait_user(step, prompt, with_shot=False)
        return
    for i, heading in enumerate(step.shots):
        signal = adapter.wait_user(step, f"{prompt} → 撮る画面: {heading}", with_shot=True)
        if signal != "shot":
            missing = step.shots[i:]
            res.note = (res.note + " " if res.note else "") + f"撮影されませんでした: {missing}"
            return
        path = _image_path(step, case_dir, heading)
        adapter.screenshot(path)
        res.images[heading] = path
