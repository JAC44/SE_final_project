"""搶答的值物件（data-model「值物件」）。全部不可變。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum

MAX_ANSWER_LENGTH = 200  # 字素群數（spec FR-009、clarify Q4）


def normalize_answer(text: str) -> str:
    """\\r\\n、\\r 換成 \\n，再 strip()（含全形空白、Tab、換行）；中間保留，不做 NFKC（research R5）。"""
    return text.replace("\r\n", "\n").replace("\r", "\n").strip()


@dataclass(frozen=True)
class Answer:
    sub_index: int  # 題內順序，1 起算，對應 AnswerCell.sub_index
    text: str  # 已正規化、非空、不超過 MAX_ANSWER_LENGTH 個字素群


@dataclass(frozen=True)
class Submission:
    question_number: str
    group_code: str  # 送出成員當下的組別（正式寫法）
    answers: tuple[Answer, ...]  # 依 sub_index 1..n 排列
    submitted_by: str  # sessionId；只存在伺服器，任何投影都不輸出
    received_seq: int  # 全域單調遞增，從 1 起
    rank: int  # 同題順位，從 1 起，不重複、不跳號
    received_at: datetime  # 伺服器時間，只供除錯；不用於排序


class DecisionKind(Enum):
    WINNER = "WINNER"
    NO_CORRECT = "NO_CORRECT"


@dataclass(frozen=True)
class ResultDecision:
    question_number: str
    kind: DecisionKind
    winner_group: str | None  # WINNER 必填；NO_CORRECT 為 None
    is_default: bool  # init_defaults() 建立時為 True；老師變更後為 False


@dataclass(frozen=True)
class ConfirmedResult:
    question_number: str
    decision: ResultDecision
    winner_answers: tuple[Answer, ...] | None  # NO_CORRECT 為 None
