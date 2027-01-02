"""evikit.cdp のユニットテスト（websockets をスタブ化して検証）。"""

import importlib
import sys
from types import ModuleType
from typing import Any

import pytest


def _load_cdp(monkeypatch: pytest.MonkeyPatch) -> Any:
    class FakeConnectionClosed(Exception):
        pass

    ws_mod = ModuleType("websockets")
    exc_mod = ModuleType("websockets.exceptions")
    exc_mod.ConnectionClosed = FakeConnectionClosed  # type: ignore[attr-defined]
    sync_mod = ModuleType("websockets.sync")
    client_mod = ModuleType("websockets.sync.client")
    client_mod.connect = lambda *args, **kwargs: None  # type: ignore[attr-defined]

    monkeypatch.setitem(sys.modules, "websockets", ws_mod)
    monkeypatch.setitem(sys.modules, "websockets.exceptions", exc_mod)
    monkeypatch.setitem(sys.modules, "websockets.sync", sync_mod)
    monkeypatch.setitem(sys.modules, "websockets.sync.client", client_mod)
    sys.modules.pop("evikit.cdp", None)
    return importlib.import_module("evikit.cdp")


def test_browser_call_converts_timeout_error_to_cdp_error(monkeypatch: pytest.MonkeyPatch) -> None:
    cdp = _load_cdp(monkeypatch)

    class TimeoutWs:
        def send(self, payload: str) -> None:
            return None

        def recv(self, timeout: float | None = None) -> str:
            raise TimeoutError("timed out")

    browser = object.__new__(cdp.Browser)
    browser._id = 0
    browser.ws = TimeoutWs()
    browser.events = []

    with pytest.raises(cdp.CdpError, match="Page.navigate がタイムアウトしました"):
        browser.call("Page.navigate", {"url": "about:blank"}, timeout=1.0)
