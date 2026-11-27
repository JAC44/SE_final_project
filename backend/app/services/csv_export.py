"""CSV 匯出：純函式（research R6、R7，contracts/csv-format.md）。只用標準 csv 與 urllib.parse。

**防公式注入與 Excel 型別防護只屬於 CSV 路徑**（``guard_formula``、``guard_answer``；後者只用在答案欄）。寫回路徑（writeback.py）以 RAW 寫入原文，不呼叫這裡的任何函式。
"""

from __future__ import annotations

import csv
import io
import re
from datetime import datetime
from urllib.parse import quote

from app.domain.answer import DecisionKind, ResultDecision, Submission
from app.domain.export import ExportRow

HEADER = ["題號", "組別", "作答格序號", "答案", "搶答順位", "是否勝出", "本題判定"]
NO_CORRECT_LABEL = "無人答對"
YES, NO = "是", "否"
# 半形 = + - @ Tab CR LF 開頭的值前置單引號（無數字例外；全形不處理）
_FORMULA_PREFIXES = "=+-@\t\r\n"
# Excel 開啟 CSV 會自動轉型的答案（只用半形數字；由 005 修訂）：
#   前導零整數、超過 15 位的純數字、數字以 / 或 - 連接、數字以 : 連接、科學記號
_EXCEL_MISREAD = re.compile(
    r"0[0-9]+"
    r"|[0-9]{16,}"
    r"|[0-9]+(?:[/-][0-9]+)+"
    r"|[0-9]+(?::[0-9]+)+"
    r"|(?:[0-9]+\.?[0-9]*|\.[0-9]+)[eE][+-]?[0-9]+"
)


def build_rows(
    question_numbers: list[str],
    submissions: dict[str, list[Submission]],
    decisions: dict[str, ResultDecision],
) -> list[ExportRow]:
    """依題目順序；同題依順位（取自提交本身，不重算）；同組依作答格序號。

    只列有送出的組；沒有任何提交的題目輸出 1 列（組別、序號、答案、順位為空）。
    """
    rows: list[ExportRow] = []
    for number in question_numbers:
        decision = decisions.get(number)
        winner = decision.winner_group if decision and decision.kind is DecisionKind.WINNER else None
        label = winner if winner is not None else NO_CORRECT_LABEL
        subs = sorted(submissions.get(number, []), key=lambda s: s.rank)
        if not subs:
            rows.append(ExportRow(number, None, None, None, None, False, label))
            continue
        for sub in subs:
            for answer in sorted(sub.answers, key=lambda a: a.sub_index):
                rows.append(
                    ExportRow(
                        question_number=number,
                        group_code=sub.group_code,
                        cell_index=answer.sub_index,
                        answer=answer.text,
                        rank=sub.rank,
                        is_winner=winner is not None and sub.group_code == winner,
                        question_decision=label,
                    )
                )
    return rows


def guard_formula(value: str) -> str:
    """值以 = + - @ Tab CR LF（半形）開頭時前置 ``'``，避免試算表軟體把它當公式執行。"""
    if value and value[0] in _FORMULA_PREFIXES:
        return "'" + value
    return value


def guard_excel_text(value: str) -> str:
    """答案去除前後空白後，整串會被 Excel 自動轉型時，在原值最前面前置 ``'``（由 005 修訂，人工驗證發現）。

    只判斷「會被轉型」的五類；不處理 = + - @ Tab CR LF 開頭（那是 ``guard_formula`` 的事）。
    """
    if _EXCEL_MISREAD.fullmatch(value.strip()):
        return "'" + value
    return value


def guard_answer(value: str) -> str:
    """**只給 CSV 答案欄用**：先防公式注入；已被處理就直接回傳（不重複加單引號），否則套用 Excel 型別防護。

    寫回路徑（writeback.py）不呼叫這裡的任何函式。
    """
    guarded = guard_formula(value)
    if guarded != value:
        return guarded
    return guard_excel_text(value)


def to_csv_bytes(rows: list[ExportRow]) -> bytes:
    """UTF-8（檔首 BOM）、列尾 CRLF；先防注入，再交給 csv 模組加引號（含逗號、雙引號、CR、LF 的欄位）。"""
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, quoting=csv.QUOTE_MINIMAL, lineterminator="\r\n")
    writer.writerow(HEADER)
    for row in rows:
        writer.writerow(
            [
                guard_formula(row.question_number),
                guard_formula(row.group_code or ""),
                "" if row.cell_index is None else str(row.cell_index),
                guard_answer(row.answer or ""),
                "" if row.rank is None else str(row.rank),
                YES if row.is_winner else NO,
                guard_formula(row.question_decision),
            ]
        )
    return ("﻿" + buffer.getvalue()).encode("utf-8")


def filename(now: datetime) -> tuple[str, str]:
    """(中文檔名, 英數備援檔名)：時間為傳入的伺服器本機時間。"""
    stamp = now.strftime("%Y%m%d-%H%M%S")
    return f"搶答結果_{stamp}.csv", f"quiz-results_{stamp}.csv"


def content_disposition(now: datetime) -> str:
    """RFC 6266／5987：支援 filename* 的瀏覽器用中文檔名，否則用英數備援。"""
    chinese, ascii_name = filename(now)
    return f'attachment; filename="{ascii_name}"; filename*=UTF-8\'\'{quote(chinese, safe="")}'
