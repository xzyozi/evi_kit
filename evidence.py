"""撮影した画像を、指示書の xlsx のエビデンス欄（`【手順n】…` の見出しの下）へ貼る。

- 入力の xlsx は変更しない。貼り付け後は、別のファイルとして保存する。
- 見出しは、シート「No.n」の B 列にある、完全一致の文字列。見つからない見出しは、結果に「未配置」として返す。
"""

from dataclasses import dataclass, field
from pathlib import Path
import re
from typing import Any

import openpyxl
from openpyxl.drawing.image import Image as XlImage
from PIL import Image

MAX_WIDTH_PX = 1000  # B〜F列の幅に収まる大きさ
MAX_HEIGHT_PX = 470  # 見出しの間隔（25行）に収まる高さ
HEADING = re.compile(r"^【手順\d+】")


@dataclass
class PasteResult:
    pasted: list[tuple[str, str]] = field(default_factory=list)  # (見出し, 画像)
    missing_heading: list[str] = field(default_factory=list)
    missing_file: list[str] = field(default_factory=list)


def scaled_size(width: int, height: int) -> tuple[int, int]:
    scale = min(MAX_WIDTH_PX / width, MAX_HEIGHT_PX / height, 1.0)
    return max(1, int(width * scale)), max(1, int(height * scale))


def find_headings(ws: Any) -> dict[str, int]:
    """シートの B 列から、`【手順n】…` の見出しとその行を集める。"""
    found: dict[str, int] = {}
    for row in range(1, ws.max_row + 1):
        v = ws.cell(row, 2).value
        if isinstance(v, str) and HEADING.match(v) and v not in found:
            found[v] = row
    return found


def paste(src: str | Path, dst: str | Path, case: int, images: dict[str, str | Path]) -> PasteResult:
    """images: {見出し: 画像ファイル}。src は変更せず、dst に保存する。"""
    src, dst = Path(src), Path(dst)
    if src.resolve() == dst.resolve():
        raise ValueError("貼り付け先は、元のファイルとは別のファイルにしてください")
    wb = openpyxl.load_workbook(src)
    name = f"No.{case}"
    if name not in wb.sheetnames:
        raise KeyError(f"シート {name} がありません")
    ws = wb[name]
    headings = find_headings(ws)
    result = PasteResult()
    for heading, path in images.items():
        if heading not in headings:
            result.missing_heading.append(heading)
            continue
        path = Path(path)
        if not path.exists():
            result.missing_file.append(str(path))
            continue
        with Image.open(path) as im:
            w, h = im.size
        img = XlImage(str(path))
        img.width, img.height = scaled_size(w, h)
        ws.add_image(img, f"B{headings[heading] + 1}")
        result.pasted.append((heading, str(path)))
    wb.save(dst)
    return result
