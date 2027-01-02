"""evikit.cdp のユニットテスト（websockets をスタブ化して検証）。"""

import base64
import importlib
import json
from pathlib import Path
import subprocess
import sys
from types import ModuleType
from typing import Any

import pytest


class _FakeConnectionClosed(Exception):
    pass


def _load_cdp(monkeypatch: pytest.MonkeyPatch) -> Any:
    ws_mod = ModuleType("websockets")
    exc_mod = ModuleType("websockets.exceptions")
    exc_mod.ConnectionClosed = _FakeConnectionClosed  # type: ignore[attr-defined]
    sync_mod = ModuleType("websockets.sync")
    client_mod = ModuleType("websockets.sync.client")
    client_mod.connect = lambda *args, **kwargs: None  # type: ignore[attr-defined]

    monkeypatch.setitem(sys.modules, "websockets", ws_mod)
    monkeypatch.setitem(sys.modules, "websockets.exceptions", exc_mod)
    monkeypatch.setitem(sys.modules, "websockets.sync", sync_mod)
    monkeypatch.setitem(sys.modules, "websockets.sync.client", client_mod)
    sys.modules.pop("evikit.cdp", None)
    return importlib.import_module("evikit.cdp")


def _make_browser(cdp: Any, ws: Any, timeout: float = 0.05) -> Any:
    browser = object.__new__(cdp.Browser)
    browser._id = 0
    browser.ws = ws
    browser.events = []
    browser.timeout = timeout
    return browser


def test_browser_call_converts_timeout_error_to_cdp_error(monkeypatch: pytest.MonkeyPatch) -> None:
    cdp = _load_cdp(monkeypatch)

    class TimeoutWs:
        def send(self, payload: str) -> None:
            return None

        def recv(self, timeout: float | None = None) -> str:
            raise TimeoutError("timed out")

    browser = _make_browser(cdp, TimeoutWs())

    with pytest.raises(cdp.CdpError, match="Page.navigate がタイムアウトしました"):
        browser.call("Page.navigate", {"url": "about:blank"}, timeout=1.0)


def test_browser_call_handles_events_errors_and_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    cdp = _load_cdp(monkeypatch)

    class QueueWs:
        def __init__(self, responses: list[dict[str, Any]]) -> None:
            self.responses = list(responses)
            self.sent: list[dict[str, Any]] = []

        def send(self, payload: str) -> None:
            self.sent.append(json.loads(payload))

        def recv(self, timeout: float | None = None) -> str:
            return json.dumps(self.responses.pop(0))

    ws = QueueWs(
        [
            {"method": "Page.loadEventFired", "params": {}},
            {"id": 1, "result": {"ok": True}},
            {"id": 2, "error": {"message": "boom"}},
        ]
    )
    browser = _make_browser(cdp, ws)
    assert browser.call("Page.enable") == {"ok": True}
    assert browser.events == [{"method": "Page.loadEventFired", "params": {}}]
    with pytest.raises(cdp.CdpError, match="Runtime.enable: boom"):
        browser.call("Runtime.enable")

    class SendClosedWs:
        def send(self, payload: str) -> None:
            raise _FakeConnectionClosed()

    with pytest.raises(cdp.CdpError, match="ブラウザが閉じられました"):
        _make_browser(cdp, SendClosedWs()).call("Page.enable")

    class RecvClosedWs:
        def send(self, payload: str) -> None:
            return None

        def recv(self, timeout: float | None = None) -> str:
            raise _FakeConnectionClosed()

    with pytest.raises(cdp.CdpError, match="ブラウザが閉じられました"):
        _make_browser(cdp, RecvClosedWs()).call("Page.enable")


def test_browser_evaluate_wait_and_navigate(monkeypatch: pytest.MonkeyPatch) -> None:
    cdp = _load_cdp(monkeypatch)
    browser = _make_browser(cdp, object(), timeout=0.05)

    monkeypatch.setattr(browser, "call", lambda method, params=None, timeout=None: {"result": {"value": 42}})
    assert browser.evaluate("1 + 1") == 42

    monkeypatch.setattr(
        browser, "call", lambda method, params=None, timeout=None: {"exceptionDetails": {"text": "ReferenceError"}}
    )
    with pytest.raises(cdp.CdpError, match="ReferenceError"):
        browser.evaluate("unknownVar")

    calls: list[str] = []

    def record_call(method: str, params: dict[str, Any] | None = None, timeout: float | None = None) -> dict[str, Any]:
        calls.append(method)
        return {}

    def record_eval(expr: str) -> bool:
        calls.append("eval")
        return True

    monkeypatch.setattr(browser, "call", record_call)
    monkeypatch.setattr(browser, "evaluate", record_eval)
    browser.navigate("https://example.com")
    assert calls[0] == "Page.navigate"
    assert "eval" in calls

    monkeypatch.setattr(browser, "evaluate", lambda expr: False)
    monkeypatch.setattr(cdp.time, "sleep", lambda _: None)
    with pytest.raises(cdp.CdpError, match="待ち合わせがタイムアウト"):
        browser.wait_text("存在しない文字", timeout=0.01)


def test_browser_click_key_visible_and_screenshot(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cdp = _load_cdp(monkeypatch)
    browser = _make_browser(cdp, object(), timeout=0.05)
    sent_calls: list[tuple[str, dict[str, Any] | None]] = []

    def fake_call(method: str, params: dict[str, Any] | None = None, timeout: float | None = None) -> dict[str, Any]:
        sent_calls.append((method, params))
        if method == "Page.captureScreenshot":
            return {"data": base64.b64encode(b"fake-png").decode()}
        return {}

    monkeypatch.setattr(browser, "call", fake_call)
    monkeypatch.setattr(browser, "evaluate", lambda expr: {"found": True, "x": 10, "y": 20})

    assert browser.is_visible("OK") is True
    browser.click_text("OK")
    browser.click_css("#submit")
    browser.click_row("行1")
    browser.press_key("Enter", "Enter", 13)
    out = tmp_path / "shot.png"
    browser.screenshot(out)

    assert out.read_bytes() == b"fake-png"
    methods = [m for m, _ in sent_calls]
    assert methods.count("Input.dispatchMouseEvent") == 9
    assert methods.count("Input.dispatchKeyEvent") == 2

    monkeypatch.setattr(browser, "evaluate", lambda expr: {"found": False})
    monkeypatch.setattr(cdp.time, "sleep", lambda _: None)
    with pytest.raises(cdp.CdpError, match="見つかりません"):
        browser.click_text("ない", exact=False)


def test_browser_close_handles_timeout_and_removes_profile(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cdp = _load_cdp(monkeypatch)
    profile = tmp_path / "profile"
    profile.mkdir()

    events: list[str] = []

    class FakeWs:
        def close(self) -> None:
            events.append("ws_close")
            raise RuntimeError("ignore")

    class FakeProc:
        def poll(self) -> None:
            return None

        def terminate(self) -> None:
            events.append("terminate")

        def wait(self, timeout: float = 5) -> int:
            raise subprocess.TimeoutExpired(cmd="msedge", timeout=timeout)

        def kill(self) -> None:
            events.append("kill")

    browser = _make_browser(cdp, FakeWs())
    browser.proc = FakeProc()
    browser.profile = profile

    browser.close()

    assert events == ["ws_close", "terminate", "kill"]
    assert not profile.exists()
