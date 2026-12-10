"""画面の構造の調査（読み取りのみ）。

ユーザーが画面を操作して、撮りたい状態にして F9 を押すたびに、次を保存する。クリックや入力は、ツールからは行わない。
- 画面の撮影（PNG）
- 画面の HTML（その時点の DOM）
- 構造の要約（JSON）: 操作できる要素の文字・役割、canvas・svg・iframe・Shadow DOM の数
目的: 要素を文字で探せるか、系統図が文字（DOM）か canvas かを、実際の画面で確認する。
"""

from collections.abc import Callable
import json
from pathlib import Path
from typing import Any

from .scenario import Step

SNAPSHOT_JS = """
(() => {
  const vis = e => { const r = e.getBoundingClientRect(); const s = getComputedStyle(e);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
  const all = Array.from(document.querySelectorAll('*'));
  const shadow = all.filter(e => e.shadowRoot).length;
  const sel = 'button,a,input,select,textarea,[role],mat-radio-button,mat-select,mat-checkbox,label,th,[tabindex]';
  const items = Array.from(document.querySelectorAll(sel)).filter(vis).slice(0, 400).map(e => ({
    tag: e.tagName.toLowerCase(), role: e.getAttribute('role') || '',
    text: (e.innerText || e.value || '').trim().replace(/\\s+/g, ' ').slice(0, 60),
    aria: e.getAttribute('aria-label') || '', id: e.id || '', type: e.type || '',
    disabled: !!e.disabled || e.getAttribute('aria-disabled') === 'true'
  }));
  return {
    title: document.title, url: location.href,
    counts: {canvas: document.querySelectorAll('canvas').length, svg: document.querySelectorAll('svg').length,
             iframe: document.querySelectorAll('iframe').length, shadow_roots: shadow, elements: all.length},
    viewport: [window.innerWidth, window.innerHeight],
    interactive: items,
    text_head: document.body ? document.body.innerText.slice(0, 2000) : ''
  };
})()
"""


def snapshot(browser: Any) -> dict[str, Any]:
    return browser.evaluate(SNAPSHOT_JS)


def summarize(snap: dict) -> str:
    c = snap["counts"]
    with_text = sum(1 for i in snap["interactive"] if i["text"] or i["aria"])
    return (
        f"要素 {c['elements']} 個 / 操作できる要素 {len(snap['interactive'])} 個（文字または aria あり {with_text}） / "
        f"canvas {c['canvas']}、svg {c['svg']}、iframe {c['iframe']}、Shadow DOM {c['shadow_roots']}"
    )


def run_probe(adapter: Any, out_dir: Path, log: Callable[[str], None] = print) -> list[Path]:
    """F9 で記録、Enter で終了。保存した PNG のパスを返す。"""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    saved: list[Path] = []
    n = 0
    while True:
        sig = adapter.wait_user(
            Step(no=n + 1, mode="manual"), "画面を撮りたい状態にして F9 で記録します（終了は Enter）", True
        )
        if sig != "shot":
            break
        n += 1
        base = out_dir / f"state_{n:02d}"
        snap = snapshot(adapter.browser)
        adapter.browser.screenshot(base.with_suffix(".png"))
        html = adapter.browser.evaluate("document.documentElement.outerHTML")
        base.with_suffix(".html").write_text(html, encoding="utf-8", newline="\n")
        base.with_suffix(".json").write_text(
            json.dumps(snap, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n"
        )
        saved.append(base.with_suffix(".png"))
        log(f"記録 {n}: {summarize(snap)}")
    return saved
