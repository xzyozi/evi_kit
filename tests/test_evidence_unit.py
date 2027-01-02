"""evikit.evidence のユニットテスト（openpyxl / Pillow をスタブ化して検証）。"""

import importlib
from pathlib import Path
import sys
from types import ModuleType
from typing import Any

import pytest


def _load_evidence(
    monkeypatch: pytest.MonkeyPatch,
    *,
    sheetnames: list[str],
    rows: dict[int, Any],
    image_size: tuple[int, int] = (2000, 1000),
) -> tuple[Any, dict[str, Any]]:
    state: dict[str, Any] = {"added": [], "saved_to": None}

    class FakeCell:
        def __init__(self, value: Any) -> None:
            self.value = value

    class FakeWorksheet:
        def __init__(self) -> None:
            self.max_row = max(rows.keys(), default=0)

        def cell(self, row: int, column: int) -> FakeCell:
            assert column == 2
            return FakeCell(rows.get(row))

        def add_image(self, img: Any, anchor: str) -> None:
            state["added"].append((img, anchor))

    ws = FakeWorksheet()

    class FakeWorkbook:
        def __init__(self) -> None:
            self.sheetnames = sheetnames

        def __getitem__(self, name: str) -> FakeWorksheet:
            return ws

        def save(self, path: Path) -> None:
            state["saved_to"] = Path(path)

    class FakeXlImage:
        def __init__(self, path: str) -> None:
            self.path = path
            self.width = 0
            self.height = 0

    class FakePilImage:
        def __init__(self, size: tuple[int, int]) -> None:
            self.size = size

        def __enter__(self) -> "FakePilImage":
            return self

        def __exit__(self, *args: object) -> None:
            return None

    openpyxl_mod = ModuleType("openpyxl")
    openpyxl_mod.load_workbook = lambda src: FakeWorkbook()  # type: ignore[attr-defined]
    drawing_mod = ModuleType("openpyxl.drawing")
    drawing_img_mod = ModuleType("openpyxl.drawing.image")
    drawing_img_mod.Image = FakeXlImage  # type: ignore[attr-defined]

    pil_mod = ModuleType("PIL")
    pil_image_mod = ModuleType("PIL.Image")
    pil_image_mod.open = lambda path: FakePilImage(image_size)  # type: ignore[attr-defined]
    pil_mod.Image = pil_image_mod  # type: ignore[attr-defined]

    monkeypatch.setitem(sys.modules, "openpyxl", openpyxl_mod)
    monkeypatch.setitem(sys.modules, "openpyxl.drawing", drawing_mod)
    monkeypatch.setitem(sys.modules, "openpyxl.drawing.image", drawing_img_mod)
    monkeypatch.setitem(sys.modules, "PIL", pil_mod)
    monkeypatch.setitem(sys.modules, "PIL.Image", pil_image_mod)
    sys.modules.pop("evikit.evidence", None)
    return importlib.import_module("evikit.evidence"), state


def test_scaled_size_respects_bounds_and_minimum(monkeypatch: pytest.MonkeyPatch) -> None:
    evidence, _ = _load_evidence(monkeypatch, sheetnames=["No.1"], rows={})

    assert evidence.scaled_size(800, 400) == (800, 400)
    assert evidence.scaled_size(2000, 800) == (1000, 400)
    assert evidence.scaled_size(1000, 940) == (500, 470)
    assert evidence.scaled_size(100000, 1) == (1000, 1)


def test_find_headings_collects_first_occurrence(monkeypatch: pytest.MonkeyPatch) -> None:
    evidence, _ = _load_evidence(monkeypatch, sheetnames=["No.1"], rows={})

    class DummyWs:
        max_row = 5

        def cell(self, row: int, column: int) -> Any:
            values = {1: "見出しではない", 2: "【手順1】表示", 3: None, 4: "【手順1】表示", 5: "【手順2】登録"}
            return type("C", (), {"value": values.get(row)})()

    assert evidence.find_headings(DummyWs()) == {"【手順1】表示": 2, "【手順2】登録": 5}


def test_paste_rejects_same_path_and_missing_sheet(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    evidence, _ = _load_evidence(monkeypatch, sheetnames=["No.99"], rows={})
    src = tmp_path / "src.xlsx"
    dst = tmp_path / "dst.xlsx"

    with pytest.raises(ValueError, match="別のファイル"):
        evidence.paste(src, src, 1, {})

    with pytest.raises(KeyError, match="No.1"):
        evidence.paste(src, dst, 1, {})


def test_paste_places_images_and_tracks_missing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    evidence, state = _load_evidence(
        monkeypatch,
        sheetnames=["No.1"],
        rows={3: "【手順1】確認", 10: "【手順2】保存"},
        image_size=(2000, 1000),
    )
    src = tmp_path / "src.xlsx"
    dst = tmp_path / "dst.xlsx"
    img_ok = tmp_path / "ok.png"
    img_ok.write_bytes(b"png")
    img_missing = tmp_path / "missing.png"

    res = evidence.paste(
        src,
        dst,
        1,
        {
            "【手順1】確認": img_ok,
            "【手順2】保存": img_missing,
            "【手順9】存在しない": img_ok,
        },
    )

    assert res.pasted == [("【手順1】確認", str(img_ok))]
    assert res.missing_file == [str(img_missing)]
    assert res.missing_heading == ["【手順9】存在しない"]
    assert state["saved_to"] == dst
    assert len(state["added"]) == 1
    xl_img, anchor = state["added"][0]
    assert anchor == "B4"
    assert (xl_img.width, xl_img.height) == (940, 470)
