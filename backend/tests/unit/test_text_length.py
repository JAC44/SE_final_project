"""count_graphemes：簡化版擴充字素群計數（research R4）。

案例與前端 Vitest 共用同一份 tests/fixtures/grapheme_cases.json。
"""

import json
from pathlib import Path

import pytest

from app.domain.text_length import count_graphemes

CASES_FILE = Path(__file__).resolve().parents[1] / "fixtures" / "grapheme_cases.json"


def case_text(case: dict) -> str:
    if "repeat" in case:
        return "".join(part["text"] * part["count"] for part in case["repeat"])
    return case["text"]


CASES = json.loads(CASES_FILE.read_text(encoding="utf-8"))


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_shared_cases(case):
    assert count_graphemes(case_text(case)) == case["expected"]


def test_cases_file_covers_every_row_of_the_contract():
    # 契約表（contracts/http-api.md 字數計算）列出的案例都在檔案中
    assert len(CASES) >= 17
    names = {c["name"] for c in CASES}
    assert len(names) == len(CASES)


def test_empty_string_is_zero():
    assert count_graphemes("") == 0


def test_leading_combining_mark_does_not_raise_and_counts_separately():
    # 純組合字元開頭：沒有前一個字素群可接，自成一群；後面的 a 另計一群
    assert count_graphemes("́a") == 2


def test_plain_codepoints_count_by_character_not_bytes():
    assert count_graphemes("中文") == 2
    assert count_graphemes("ＡＢ") == 2  # 全形英文各 1


def test_zwj_joins_next_character_only_once():
    # ZWJ 之後只吃一個字元；再下一個字元是新的一群
    assert count_graphemes("\U0001f468‍\U0001f469\U0001f469") == 2


def test_trailing_zwj_does_not_raise():
    assert count_graphemes("\U0001f468‍") == 1


def test_three_regional_indicators_make_two_groups():
    assert count_graphemes("\U0001f1f9\U0001f1fc\U0001f1ef") == 2


def test_lone_cr_and_lone_lf_each_count_one():
    assert count_graphemes("a\rb") == 3
    assert count_graphemes("a\nb") == 3
