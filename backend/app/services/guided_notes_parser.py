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


def _header_flags(text: str) -> tuple[bool, bool]:
    """(符合題號類關鍵字, 符合作答類關鍵字)；classify_header 與 is_description_header 共用。"""
    compact = re.sub(r"\s+", "", text)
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
    return is_number, is_answer


def classify_header(text: str) -> str | None:
    """"number"、"answer" 或 None。同格兩類都符合、或超過 10 字都不採用。"""
    compact = re.sub(r"\s+", "", text)
    if not compact or len(compact) > MAX_HEADER_LENGTH:
        return None
    is_number, is_answer = _header_flags(text)
    if is_number == is_answer:
        return None
    return "number" if is_number else "answer"


# ---- 敘述表頭（003，research D1） ----

MAX_DESCRIPTION_LENGTH = 500  # 以字元數（Unicode code point）計
MAX_DESCRIPTION_HEADER_LENGTH = 11  # len("Description")；見 is_description_header 的說明
_DESCRIPTION_WORDS_CN = ("題目", "題幹", "敘述", "問題")  # 中文以包含比對
_DESCRIPTION_WORD_EN = re.compile(
    r"(?<![A-Za-z])(?:Question|Description|Prompt|Stem)(?![A-Za-z])", re.IGNORECASE
)


def is_description_header(text: str) -> bool:
    """敘述欄表頭：去除空白後 1～11 字；已算題號類或作答類關鍵字的格子（含兩類兼具）一律不採用。

    上限比題號／作答表頭的 10 字多 1：英文關鍵字 `Description` 本身就有 11 個字母，
    而 tasks T005 要求 `description` 必須被辨識（與 research D1 寫的「1～10 字」不一致，以測試為準）。
    """
    compact = re.sub(r"\s+", "", text)
    if not compact or len(compact) > MAX_DESCRIPTION_HEADER_LENGTH:
        return False
    is_number, is_answer = _header_flags(text)
    if is_number or is_answer:
        return False
    return any(w in compact for w in _DESCRIPTION_WORDS_CN) or bool(_DESCRIPTION_WORD_EN.search(text))


# ---- 小題標號（由 005 修訂，contracts/changes-to-002.md） ----

# 括號包住的小題編號：數字、英文字母或中文數字；全形括號在 normalize_cell（NFKC）後已是半形
_SUB_LABEL = re.compile(rf"\((?:\d{{1,3}}|[A-Za-z]{{1,2}}|[{_CN}]{{1,3}})\)")


def is_sub_label(text: str) -> bool:
    """`（1）`、`(a)`、`（一）` 這類小題標號；`1`、`1.`、一般文字都不是。text 須已 normalize_cell。"""
    return _SUB_LABEL.fullmatch(re.sub(r"\s+", "", text)) is not None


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

    def find_header(self) -> tuple[int, int, int, int | None] | None:
        """回傳 (表頭列, 題號欄, 作答欄, 敘述欄或 None)。

        敘述欄只在同一列、題號欄與作答欄之間由左到右找，所以不影響前三個值（003 FR-003）。
        """
        for r in range(self.last_row):
            number_col = answer_col = None
            for c in range(self.max_col + 1):
                kind = classify_header(self.g.cell(r, c))
                if kind == "number" and number_col is None:
                    number_col = c
                elif kind == "answer" and number_col is not None and answer_col is None:
                    answer_col = c
            if number_col is not None and answer_col is not None:
                description_col = next(
                    (
                        c
                        for c in range(number_col + 1, answer_col)
                        if is_description_header(self.g.cell(r, c))
                    ),
                    None,
                )
                return r, number_col, answer_col, description_col
        return None

    def _answer_range_end(self, header_row: int | None, answer_col: int) -> int:
        """作答欄範圍的結束欄（不含）：表頭是合併儲存格時取合併範圍的結束欄，否則單欄（由 005 修訂）。"""
        if header_row is not None:
            m = self.g.merge_at(header_row, answer_col)
            if m is not None and m.top_left == (header_row, answer_col) and m.end_col > answer_col:
                return m.end_col
        return answer_col + 1

    def _target_col(self, r: int, answer_col: int, answer_end: int) -> int:
        """該列的作答目標欄（由 005 修訂）：最左格不屬於合併、是小題標號且右側還有格 → 右邊緊鄰的欄；否則最左欄。

        只看最左格的內容，不看右格，所以寫回後重新解析的位置不變。
        """
        if (
            answer_end - answer_col >= 2
            and self.g.merge_at(r, answer_col) is None
            and is_sub_label(self.g.cell(r, answer_col))
        ):
            return answer_col + 1
        return answer_col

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
            header_row, number_col, answer_col, description_col = header
            start, detected_by = header_row + 1, "HEADER"
        else:
            fallback = self.find_fallback()
            if fallback is None:
                return None
            start, number_col, answer_col = fallback
            header_row, detected_by, description_col = None, "FALLBACK", None  # 備援不辨識敘述欄
        if answer_col <= number_col:
            return None
        answer_end = self._answer_range_end(header_row, answer_col)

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
                row, end, number_col, answer_col, answer_end, description_col, text, next_number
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
        layout = SheetLayout(
            self.g.name,
            header_row,
            number_col,
            answer_col,
            detected_by,  # type: ignore[arg-type]
            description_col,
            answer_end,
        )
        return _Found(layout, questions)

    def _description_of(
        self, answer_row: int, answer_col: int, description_col: int | None
    ) -> tuple[str, bool]:
        """作答格的題目敘述與是否被截斷（003 research D2、D4）。

        涵蓋列：作答格為縱向合併的左上角時用合併的所有列，否則只有該列。依列順序讀敘述欄，
        在合併內改取左上角、同一來源只取一次；每格取 text()（不做 NFKC）去除前後空白，
        非空者以 "\\n" 串接，再去除整體前後空白；超過 500 字只保留前 500 字並標示截斷。
        """
        if description_col is None:
            return "", False
        merge = self.g.merge_at(answer_row, answer_col)
        if merge is not None and merge.top_left == (answer_row, answer_col):
            rows = range(merge.start_row, merge.end_row)
        else:
            rows = range(answer_row, answer_row + 1)
        seen: set[tuple[int, int]] = set()
        parts: list[str] = []
        for r in rows:
            source_merge = self.g.merge_at(r, description_col)
            source = source_merge.top_left if source_merge else (r, description_col)
            if source in seen:
                continue
            seen.add(source)
            piece = self.g.text(*source).strip()
            if piece:
                parts.append(piece)
        text = "\n".join(parts).strip()
        if len(text) > MAX_DESCRIPTION_LENGTH:
            return text[:MAX_DESCRIPTION_LENGTH], True
        return text, False

    def _make_answer_cell(
        self, r: int, answer_col: int, sub_index: int, description_col: int | None
    ) -> AnswerCell:
        description, truncated = self._description_of(r, answer_col, description_col)
        return AnswerCell(self.g.name, to_a1(r, answer_col), sub_index, description, truncated)

    def _answer_cells(
        self,
        row: int,
        end: int,
        number_col: int,
        answer_col: int,
        answer_end: int,
        description_col: int | None,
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
            target = self._target_col(r, answer_col, answer_end)  # 由 005 修訂：小題標號右邊的格
            m = self.g.merge_at(r, target)
            if m is None:
                cells.append(self._make_answer_cell(r, target, len(cells) + 1, description_col))
            elif m.top_left == (r, target):
                if m.end_row > end:
                    crossed = True
                    self.errors.append(
                        f"{self.loc(r, target)}：作答格跨越題號 {number} 與 {next_number}"
                    )
                else:
                    cells.append(self._make_answer_cell(r, target, len(cells) + 1, description_col))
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
