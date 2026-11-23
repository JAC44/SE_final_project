"""試算表資料模型：與 Google Sheets API 回應一致的快照（research R6、data-model）。"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from urllib.parse import parse_qs, urlparse

from app.domain.import_error import ACCEPTABLE_FORMATS, ImportError, ImportErrorCode

_ID_PATTERN = re.compile(r"[A-Za-z0-9_-]{20,}")
_DOCS_PATH = re.compile(r"/spreadsheets/(?:u/\d+/)?d/([A-Za-z0-9_-]+)")
_DRIVE_FILE_PATH = re.compile(r"/file/d/([A-Za-z0-9_-]+)")

CellValue = str | int | float | None


def normalize_cell(v: CellValue) -> str:
    """None → ""；整數值的數字轉成不帶小數的字串；字串做 NFKC 並去除前後空白。"""
    if v is None:
        return ""
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        return str(int(v)) if v.is_integer() else str(v)
    return unicodedata.normalize("NFKC", str(v)).strip()


def column_letter(c: int) -> str:
    """0 起算的欄 → 字母（0 → A、26 → AA）。"""
    if c < 0:
        raise ValueError("欄不可為負數")
    letters = ""
    c += 1
    while c:
        c, rem = divmod(c - 1, 26)
        letters = chr(ord("A") + rem) + letters
    return letters


def to_a1(r: int, c: int) -> str:
    """0 起算的列欄 → A1（(4, 6) → G5）。"""
    return f"{column_letter(c)}{r + 1}"


@dataclass(frozen=True)
class SpreadsheetRef:
    spreadsheet_id: str

    @classmethod
    def parse(cls, source: str) -> "SpreadsheetRef":
        text = (source or "").strip()
        if text:
            if _ID_PATTERN.fullmatch(text):
                return cls(text)
            ref_id = cls._id_from_url(text)
            if ref_id is not None:
                return cls(ref_id)
        raise ImportError(
            ImportErrorCode.INVALID_LINK, extra={"acceptableFormats": list(ACCEPTABLE_FORMATS)}
        )

    @staticmethod
    def _id_from_url(text: str) -> str | None:
        try:
            url = urlparse(text)
        except ValueError:
            return None
        if url.scheme not in ("http", "https"):
            return None
        host = (url.hostname or "").lower()
        candidate: str | None = None
        if host == "docs.google.com":
            m = _DOCS_PATH.search(url.path)
            candidate = m.group(1) if m else None
        elif host == "drive.google.com":
            if url.path.rstrip("/") == "/open":
                ids = parse_qs(url.query).get("id")
                candidate = ids[0] if ids else None
            else:
                m = _DRIVE_FILE_PATH.search(url.path)
                candidate = m.group(1) if m else None
        if candidate is not None and _ID_PATTERN.fullmatch(candidate):
            return candidate
        return None


@dataclass(frozen=True)
class GridRange:
    """0 起算、結束不含（對應 startRowIndex 等）。"""

    start_row: int
    end_row: int
    start_col: int
    end_col: int

    def contains(self, r: int, c: int) -> bool:
        return self.start_row <= r < self.end_row and self.start_col <= c < self.end_col

    @property
    def top_left(self) -> tuple[int, int]:
        return (self.start_row, self.start_col)


@dataclass
class SheetGrid:
    name: str
    index: int
    values: list[list[CellValue]] = field(default_factory=list)
    merges: list[GridRange] = field(default_factory=list)

    def cell(self, r: int, c: int) -> str:
        """超出 values 範圍回 ""；回傳 normalize_cell 後的字串。"""
        if r < 0 or c < 0 or r >= len(self.values):
            return ""
        row = self.values[r]
        if c >= len(row):
            return ""
        return normalize_cell(row[c])

    def text(self, r: int, c: int) -> str:
        """顯示文字（題目敘述用）：不做 NFKC、不去除空白；"\\r\\n"、"\\r" 轉成 "\\n"。

        None → ""；數字沿用 normalize_cell 的規則；超出範圍回 ""。cell() 不受影響，仍給題號與表頭辨識用。
        """
        if r < 0 or c < 0 or r >= len(self.values):
            return ""
        row = self.values[r]
        if c >= len(row):
            return ""
        value = row[c]
        if isinstance(value, str):
            return value.replace("\r\n", "\n").replace("\r", "\n")
        return normalize_cell(value)

    def merge_at(self, r: int, c: int) -> GridRange | None:
        for m in self.merges:
            if m.contains(r, c):
                return m
        return None

    @property
    def last_row(self) -> int:
        """最後一列之後的列數：max(len(values), 所有 merges 的 end_row)。"""
        return max([len(self.values), *(m.end_row for m in self.merges)])


@dataclass
class SpreadsheetSnapshot:
    spreadsheet_id: str
    title: str
    sheets: list[SheetGrid] = field(default_factory=list)
