"""GuidedNotesParser：把試算表快照辨識成題號與作答格（純函式，research R8、R9）。

不 import integrations 或任何 I/O 模組；不寫死任何儲存格、列、欄或工作表名稱（原則 IV）。
失敗時拋出 ImportError，不回傳部分結果。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.domain.import_error import ImportError, ImportErrorCode
from app.domain.question import AnswerCell, Question, SheetLayout
from app.domain.spreadsheet import GridRange, SheetGrid, SpreadsheetSnapshot, to_a1

MAX_QUESTIONS = 200
MAX_HEADER_LENGTH = 10

# ---- 題號格式（R8）：比對前已去除所有空白，故 `Q 1`、`第 1 題` 也符合 ----

_CN = "一二三四五六七八九十"
_NUMBER_PATTERNS = [
    re.compile(r"(\d{1,9})[.、)]?"),
    re.compile(r"\((\d{1,9})\)"),
    re.compile(r"[Qq]\.?(\d{1,9})"),
    re.compile(r"第(\d{1,9})題"),
    re.compile(rf"([{_CN}]+)"),
    re.compile(rf"\(([{_CN}]+)\)"),
    re.compile(rf"([{_CN}]+)、"),
    re.compile(rf"第([{_CN}]+)題"),
]
_DIGITS = {c: i for i, c in enumerate("一二三四五六七八九", start=1)}


def _chinese_to_int(text: str) -> int | None:
    """中文數字 1～99：一、十、十二、二十、二十三。"""
    if text.count("十") > 1:
        return None
    if "十" in text:
        left, right = text.split("十")
        if len(left) > 1 or len(right) > 1:
            return None
        tens = _DIGITS.get(left) if left else 1
        ones = _DIGITS.get(right) if right else 0
        if tens is None or ones is None:
            return None
        return tens * 10 + ones
    return _DIGITS.get(text) if len(text) == 1 else None


def parse_number(text: str) -> int | None:
    """整格符合題號格式則回傳題號數值，否則 None。text 須已 normalize_cell。"""
    compact = re.sub(r"\s+", "", text)
    if not compact:
        return None
    for pattern in _NUMBER_PATTERNS:
        m = pattern.fullmatch(compact)
        if m:
            token = m.group(1)
            return int(token) if token.isdigit() else _chinese_to_int(token)
    return None


# ---- 表頭關鍵字（R8） ----

_NUMBER_WORDS_CN = ("題號", "編號", "題次", "序號")
_ANSWER_WORDS_CN = ("作答", "答案", "回答", "解答", "填答")  # 作答區 已含「作答」
_NUMBER_WORD_EN = re.compile(r"(?<![A-Za-z])No(?![A-Za-z])", re.IGNORECASE)  # No、No.、Question No
_ANSWER_WORD_EN = re.compile(r"(?<![A-Za-z])(?:Answer|Ans|Response)(?![A-Za-z])", re.IGNORECASE)


def classify_header(text: str) -> str | None:
    """"number"、"answer" 或 None。同格兩類都符合、或超過 10 字都不採用。"""
    compact = re.sub(r"\s+", "", text)
    if not compact or len(compact) > MAX_HEADER_LENGTH:
        return None
    is_number = (
        any(w in compact for w in _NUMBER_WORDS_CN)
        or bool(_NUMBER_WORD_EN.search(text))
        or compact == "#"
        or compact.upper() == "Q"
    )
    is_answer = (
        any(w in compact for w in _ANSWER_WORDS_CN)
        or bool(_ANSWER_WORD_EN.search(text))
        or compact == "答"
    )
    if is_number == is_answer:
        return None
    return "number" if is_number else "answer"


# ---- 結果 ----


@dataclass
class ParseResult:
    questions: list[Question] = field(default_factory=list)
    layouts: list[SheetLayout] = field(default_factory=list)


@dataclass
class _Found:
    """單一工作表的辨識結果（尚未做全表檢查）。"""

    layout: SheetLayout
    questions: list[Question]


# 列的分類
_CONTENT, _BLANK, _SEPARATOR = "CONTENT", "BLANK", "SEPARATOR"


class _SheetParser:
    def __init__(self, grid: SheetGrid, errors: list[str]):
        self.g = grid
        self.errors = errors
        self.last_row = grid.last_row
        self.max_col = self._max_col()

    def _max_col(self) -> int:
        best = -1
        for r in range(len(self.g.values)):
            for c in range(len(self.g.values[r]) - 1, -1, -1):
                if self.g.cell(r, c):
                    best = max(best, c)
                    break
        for m in self.g.merges:
            best = max(best, m.end_col - 1)
        return best

    def loc(self, r: int, c: int) -> str:
        return f"{self.g.name}!{to_a1(r, c)}"

    # ---- 列分類（只看題號欄到最右側有內容或合併的欄之間） ----

    def row_kind(self, r: int, number_col: int) -> str:
        for c in range(number_col, self.max_col + 1):
            if self.g.cell(r, c):
                return _CONTENT
        for m in self.g.merges:
            if (
                m.start_row == r
                and m.end_row == r + 1
                and m.end_col - m.start_col >= 2
                and m.start_col <= number_col < m.end_col
            ):
                return _SEPARATOR
        return _BLANK

    # ---- 版面：表頭 → 備援 ----

    def find_header(self) -> tuple[int, int, int] | None:
        for r in range(self.last_row):
            number_col = answer_col = None
            for c in range(self.max_col + 1):
                kind = classify_header(self.g.cell(r, c))
                if kind == "number" and number_col is None:
                    number_col = c
                elif kind == "answer" and number_col is not None and answer_col is None:
                    answer_col = c
            if number_col is not None and answer_col is not None:
                return r, number_col, answer_col
        return None

    def _spans_columns(self, r: int, c: int) -> bool:
        m = self.g.merge_at(r, c)
        return m is not None and m.end_col - m.start_col >= 2

    def find_fallback(self) -> tuple[int, int, int] | None:
        """回傳 (內容起始列, 題號欄, 作答欄)；找不到則 None。"""
        number_col = start = None
        for c in range(self.max_col + 1):
            for r in range(self.last_row):
                text = self.g.cell(r, c)
                if text and parse_number(text) is not None and not self._spans_columns(r, c):
                    if number_col is None or c < number_col:
                        number_col, start = c, r
                    break
            if number_col is not None:
                break
        if number_col is None or start is None:
            return None
        rows = [
            r for r in range(start, self.last_row) if self.row_kind(r, number_col) == _CONTENT
        ]
        for c in range(self.max_col, number_col, -1):
            for r in rows:
                if self.g.cell(r, c) or self.g.merge_at(r, c):
                    m = self.g.merge_at(r, c)
                    answer_col = m.start_col if m and m.end_col - m.start_col >= 2 else c
                    return (start, number_col, answer_col) if answer_col > number_col else None
        return None

    # ---- 解析單一工作表 ----

    def parse(self, first_order: int) -> _Found | None:
        header = self.find_header()
        if header is not None:
            header_row, number_col, answer_col = header
            start, detected_by = header_row + 1, "HEADER"
        else:
            fallback = self.find_fallback()
            if fallback is None:
                return None
            start, number_col, answer_col = fallback
            header_row, detected_by = None, "FALLBACK"
        if answer_col <= number_col:
            return None

        number_cells: list[tuple[int, str, int]] = []  # (列, 顯示寫法, 數值)
        unrecognized: list[tuple[int, str]] = []
        for r in range(start, self.last_row):
            text = self.g.cell(r, number_col)
            if not text:
                continue
            value = parse_number(text)
            if value is None:
                unrecognized.append((r, text))
            else:
                number_cells.append((r, text, value))
        if not number_cells:
            return None  # 沒有題號格：整個工作表忽略

        for r, text in unrecognized:
            self.errors.append(f"{self.loc(r, number_col)}：題號欄有無法辨識的內容「{text}」")

        questions: list[Question] = []
        for i, (row, text, value) in enumerate(number_cells):
            end = number_cells[i + 1][0] if i + 1 < len(number_cells) else self.last_row
            next_number = number_cells[i + 1][1] if i + 1 < len(number_cells) else None
            answer_cells = self._answer_cells(
                row, end, number_col, answer_col, text, next_number
            )
            questions.append(
                Question(
                    number=text,
                    number_value=value,
                    order=first_order + i,
                    sheet_name=self.g.name,
                    number_cell=to_a1(row, number_col),
                    answer_cells=answer_cells,
                )
            )
        layout = SheetLayout(self.g.name, header_row, number_col, answer_col, detected_by)  # type: ignore[arg-type]
        return _Found(layout, questions)

    def _answer_cells(
        self,
        row: int,
        end: int,
        number_col: int,
        answer_col: int,
        number: str,
        next_number: str | None,
    ) -> list[AnswerCell]:
        # 題號格縱向合併範圍內的列，不論是否空白都屬於該題
        number_merge = self.g.merge_at(row, number_col)
        protected = (
            set(range(number_merge.start_row, number_merge.end_row))
            if number_merge and number_merge.top_left == (row, number_col)
            else {row}
        )
        cells: list[AnswerCell] = []
        crossed = False
        for r in range(row, end):
            if r not in protected and self.row_kind(r, number_col) != _CONTENT:
                continue  # 分隔列、空白列不產生作答格
            m = self.g.merge_at(r, answer_col)
            if m is None:
                cells.append(AnswerCell(self.g.name, to_a1(r, answer_col), len(cells) + 1))
            elif m.top_left == (r, answer_col):
                if m.end_row > end:
                    crossed = True
                    self.errors.append(
                        f"{self.loc(r, answer_col)}：作答格跨越題號 {number} 與 {next_number}"
                    )
                else:
                    cells.append(AnswerCell(self.g.name, to_a1(r, answer_col), len(cells) + 1))
            # 其餘：縱向延續（已計入）或被左側合併蓋過（不是作答格）→ 略過
        if not cells and not crossed:
            self.errors.append(f"{self.loc(row, number_col)}：題號 {number} 沒有作答格")
        return cells


def parse(snapshot: SpreadsheetSnapshot) -> ParseResult:
    errors: list[str] = []
    questions: list[Question] = []
    layouts: list[SheetLayout] = []
    locations: dict[int, str] = {}

    for grid in snapshot.sheets:
        found = _SheetParser(grid, errors).parse(len(questions) + 1)
        if found is None:
            continue
        layouts.append(found.layout)
        for q in found.questions:
            where = f"{q.sheet_name}!{q.number_cell}"
            if q.number_value in locations:
                errors.append(f"{where}：題號 {q.number} 重複（另見 {locations[q.number_value]}）")
            else:
                locations[q.number_value] = where
            questions.append(q)

    if len(questions) > MAX_QUESTIONS:
        over = questions[MAX_QUESTIONS]
        errors.append(
            f"{over.sheet_name}!{over.number_cell}：題數 {len(questions)} 超過上限 {MAX_QUESTIONS}"
        )
    if errors:
        raise ImportError(ImportErrorCode.CONTENT_MISMATCH, details=errors)
    if not questions:
        raise ImportError(ImportErrorCode.NO_QUESTIONS_FOUND)
    return ParseResult(questions, layouts)
