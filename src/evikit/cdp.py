"""Edge を DevTools プロトコル（CDP）で操作する最小の実装。追加の導入は不要（websockets は導入済み）。

- Edge を `--remote-debugging-port` 付きで、専用のプロファイルで起動する（普段のプロファイルには触れない）。
- 操作は、要素の文字（表示されているテキスト）で探して、実際のマウスイベントでクリックする。
- 制約: iframe と Shadow DOM の中の要素は探せない。ブラウザのネイティブのダイアログ（alert、confirm）は扱わない。
"""

import base64
import json
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import time
from typing import Any
import urllib.request

from websockets.exceptions import ConnectionClosed
from websockets.sync.client import connect

EDGE_CANDIDATES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
]
VIEWPORT = (1680, 1050)

# 画面に見えていて、表示テキストが一致する要素のうち、いちばん内側のものを探して、中心の座標を返す
FIND_JS = """
((want, exact, within, index) => {
  const sel = within || [
    'button', '[role=button]', 'a', 'input[type=button]', 'input[type=submit]',
    'label', 'mat-radio-button', '[role=radio]', '[role=option]', '[role=menuitem]',
    '[role=tab]', 'li', 'td', 'th', 'span', 'div', 'p', 'h1', 'h2', 'h3'
  ].join(',');
  const vis = e => { const r = e.getBoundingClientRect(); const s = getComputedStyle(e);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
  // 空白と改行を無視する（画面のボタンは「ホームに」と「戻る」の間に改行がある）
  const norm = s => (s || '').replace(/\\s+/g, '');
  const w = norm(want);
  const txt = e => norm((e.innerText || e.value || '').trim());
  let hits = Array.from(document.querySelectorAll(sel)).filter(
    e => vis(e) && (exact ? txt(e) === w : txt(e).includes(w))
  );
  hits = hits.filter(e => !hits.some(o => o !== e && e.contains(o)));
  if (!hits.length) return {found: false};
  const e = hits[index < 0 ? hits.length + index : index];   // index=-1 は、いちばん後ろ（例: 下の「表示」ボタン）
  if (!e) return {found: false};
  e.scrollIntoView({block: 'center', inline: 'center'});
  const r = e.getBoundingClientRect();
  return {found: true, n: hits.length, x: r.left + r.width / 2, y: r.top + r.height / 2};
})
"""

# 表の行（行のどこかのセルの文字が一致）の、選択用のラジオボタンの中心の座標を返す
ROW_JS = """
((want) => {
  const norm = s => (s || '').replace(/\\s+/g, '');
  const vis = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
  const w = norm(want);
  for (const tr of document.querySelectorAll('tr')) {
    if (!vis(tr)) continue;
    if (!Array.from(tr.querySelectorAll('td')).some(td => norm(td.innerText) === w)) continue;
    const radio = tr.querySelector('mat-radio-button, input[type=radio]');
    if (!radio) return {found: false};
    radio.scrollIntoView({block: 'center'});
    const r = radio.getBoundingClientRect();
    return {found: true, x: r.left + r.width / 2, y: r.top + r.height / 2};
  }
  return {found: false};
})
"""

# 条件に合う、見えている要素（CSS）の中心の座標を返す
CSS_JS = """
((selector, index) => {
  const vis = e => { const r = e.getBoundingClientRect(); const s = getComputedStyle(e);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
  const hits = Array.from(document.querySelectorAll(selector)).filter(vis);
  const e = hits[index < 0 ? hits.length + index : index];
  if (!e) return {found: false};
  e.scrollIntoView({block: 'center'});
  const r = e.getBoundingClientRect();
  return {found: true, x: r.left + r.width / 2, y: r.top + r.height / 2};
})
"""

KEY_HOOK = """
window.__signal = null;
window.addEventListener('keydown', (e) => {
  if (e.key === 'F9') { window.__signal = 'shot'; e.preventDefault(); }
  if (e.key === 'F10') { window.__signal = 'next'; e.preventDefault(); }
}, true);
"""


class CdpError(RuntimeError):
    pass


def find_edge() -> str:
    for p in EDGE_CANDIDATES:
        if Path(p).exists():
            return p
    raise CdpError("Edge（msedge.exe）が見つかりません")


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Browser:
    """Edge を起動して、1つのページを操作する。"""

    def __init__(
        self, url: str = "about:blank", headless: bool = False, timeout: float = 15.0, edge_path: str | None = None
    ):
        self.timeout = timeout
        self.headless = headless
        self.port = _free_port()
        self.profile = tempfile.mkdtemp(prefix="evidence_tool_edge_")
        args = [
            edge_path or find_edge(),
            f"--remote-debugging-port={self.port}",
            "--remote-allow-origins=*",
            f"--user-data-dir={self.profile}",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-extensions",
            f"--window-size={VIEWPORT[0]},{VIEWPORT[1]}",
        ]
        args += ["--headless=new", "--disable-gpu", "about:blank"] if headless else [f"--app={url}"]
        self.proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self._id = 0
        self.events: list[dict] = []
        try:
            # 長い待ち（混雑量計算は約3分）の間、何も通信しなくても切れないように、自動の生存確認（ping）を止める
            self.ws = connect(self._page_ws_url(), max_size=None, open_timeout=10, ping_interval=None)
            self.call("Page.enable")
            self.call("Runtime.enable")
            self.call("Page.addScriptToEvaluateOnNewDocument", {"source": KEY_HOOK})
            if headless:  # 画面の大きさを、実際の画面（1680×1050）に揃える
                self.call(
                    "Emulation.setDeviceMetricsOverride",
                    {"width": VIEWPORT[0], "height": VIEWPORT[1], "deviceScaleFactor": 1, "mobile": False},
                )
                if url != "about:blank":
                    self.navigate(url)
            else:
                self.wait_load()
            self.evaluate(KEY_HOOK)
        except Exception:
            self.close()
            raise

    # --- 通信 ---
    def _page_ws_url(self) -> str:
        deadline = time.time() + 20
        while time.time() < deadline:
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/json/list", timeout=2) as r:
                    pages = [t for t in json.load(r) if t.get("type") == "page"]
                if pages:
                    return pages[0]["webSocketDebuggerUrl"]
            except OSError:
                pass
            time.sleep(0.3)
        raise CdpError("Edge の遠隔操作に接続できません（起動に失敗したか、ポリシーで遠隔デバッグが禁止されています）")

    def call(self, method: str, params: dict | None = None, timeout: float | None = None) -> dict:
        self._id += 1
        mid = self._id
        try:
            self.ws.send(json.dumps({"id": mid, "method": method, "params": params or {}}))
        except ConnectionClosed as e:
            raise CdpError("ブラウザが閉じられました") from e
        deadline = time.time() + (timeout or 30)
        while True:
            remaining = deadline - time.time()
            if remaining <= 0:
                raise CdpError(f"{method} がタイムアウトしました")
            try:
                msg = json.loads(self.ws.recv(timeout=remaining))
            except ConnectionClosed as e:
                raise CdpError("ブラウザが閉じられました") from e
            except TimeoutError as e:
                raise CdpError(f"{method} がタイムアウトしました") from e
            if msg.get("id") == mid:
                if "error" in msg:
                    raise CdpError(f"{method}: {msg['error'].get('message')}")
                return msg.get("result", {})
            if "method" in msg:
                self.events.append(msg)

    # --- 操作 ---
    def evaluate(self, expression: str) -> Any:
        r = self.call("Runtime.evaluate", {"expression": expression, "returnByValue": True, "awaitPromise": True})
        if "exceptionDetails" in r:
            raise CdpError("ページ内のスクリプトでエラー: " + str(r["exceptionDetails"].get("text")))
        return r.get("result", {}).get("value")

    def wait_load(self) -> None:
        self.wait_until("document.readyState === 'complete'")

    def navigate(self, url: str) -> None:
        self.call("Page.navigate", {"url": url})
        self.wait_load()
        self.evaluate(KEY_HOOK)

    def wait_until(self, js_condition: str, timeout: float | None = None) -> None:
        deadline = time.time() + (timeout or self.timeout)
        while time.time() < deadline:
            try:
                if self.evaluate(f"!!({js_condition})"):
                    return
            except CdpError:
                pass  # 画面の切り替え中は、評価に失敗することがある
            time.sleep(0.2)
        raise CdpError(f"待ち合わせがタイムアウトしました: {js_condition}")

    def _locate(self, js_call: str, what: str) -> dict:
        deadline = time.time() + self.timeout
        while time.time() < deadline:
            r = self.evaluate(js_call)
            if r and r.get("found"):
                return r
            time.sleep(0.2)
        raise CdpError(f"画面に{what}が見つかりません")

    def _find(self, text: str, exact: bool = True, within: str | None = None, index: int = 0) -> dict:
        call = f"{FIND_JS}({json.dumps(text)}, {json.dumps(exact)}, {json.dumps(within)}, {index})"
        return self._locate(call, f"「{text}」")

    def is_visible(self, text: str, exact: bool = True, within: str | None = None) -> bool:
        r = self.evaluate(f"{FIND_JS}({json.dumps(text)}, {json.dumps(exact)}, {json.dumps(within)}, 0)")
        return bool(r and r.get("found"))

    def _click_at(self, x: float, y: float) -> None:
        for t, extra in (
            ("mouseMoved", {}),
            ("mousePressed", {"button": "left", "clickCount": 1}),
            ("mouseReleased", {"button": "left", "clickCount": 1}),
        ):
            self.call("Input.dispatchMouseEvent", {"type": t, "x": x, "y": y, **extra})

    def click_text(self, text: str, exact: bool = True, within: str | None = None, index: int = 0) -> None:
        """表示されている文字で要素を探して、クリックする。within は探す範囲の CSS、index=-1 は最後の1つ。"""
        r = self._find(text, exact, within, index)
        self._click_at(r["x"], r["y"])

    def click_css(self, selector: str, index: int = 0) -> None:
        r = self._locate(f"{CSS_JS}({json.dumps(selector)}, {index})", f"要素（{selector}）")
        self._click_at(r["x"], r["y"])

    def click_row(self, text: str) -> None:
        """表の行（セルの文字が一致）の、選択用のラジオボタンを押す。"""
        r = self._locate(f"{ROW_JS}({json.dumps(text)})", f"表の行「{text}」")
        self._click_at(r["x"], r["y"])

    def wait_text(self, text: str, timeout: float | None = None) -> None:
        """画面に文字が出るのを待つ（空白と改行は無視する）。"""
        want = json.dumps("".join(text.split()))
        self.wait_until(f"document.body && document.body.innerText.replace(/\\s+/g, '').includes({want})", timeout)

    def press_key(self, key: str, code: str, vk: int) -> None:
        for t in ("rawKeyDown", "keyUp"):
            self.call("Input.dispatchKeyEvent", {"type": t, "key": key, "code": code, "windowsVirtualKeyCode": vk})

    def screenshot(self, path: str | Path) -> None:
        data = self.call("Page.captureScreenshot", {"format": "png"})["data"]
        Path(path).write_bytes(base64.b64decode(data))

    def close(self) -> None:
        try:
            self.ws.close()
        except Exception:
            pass
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        shutil.rmtree(self.profile, ignore_errors=True)
