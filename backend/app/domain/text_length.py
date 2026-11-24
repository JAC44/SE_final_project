"""字數計算：「畫面上看到的一個字」＝簡化版 Unicode 擴充字素群（UAX #29）。

只用標準程式庫（research R4、R15）。規則（依序判斷「目前字元是否接在前一個字素群之後」）：

1. ``\\r\\n`` 算一個；
2. 組合字元（``Mn``、``Me``、``Mc``，含 U+20E3 鍵帽）接在前面；
3. 變體選擇符 U+FE00–FE0F、U+E0100–E01EF 接在前面；
4. 膚色修飾符 U+1F3FB–1F3FF 接在前面；
5. 標籤字元 U+E0020–E007F 接在前面（英格蘭旗幟等）；
6. 零寬連接符 U+200D 接在前面，且它後面的下一個字元也接在同一群（家庭、職業等組合型表情）；
7. 區域指示符 U+1F1E6–1F1FF 兩兩成對算一個（國旗）；
8. 韓文字母 L＋V（＋T）連續組合算一個；
9. 其他字元各自開始新的字素群（中文、全形標點、英數各 1 字）。

少數罕見序列（例如印度文字連字）可能比瀏覽器多算；多算只會讓上限更嚴格，不會讓過長答案通過。
伺服器的計數才是準則；前端的 ``Intl.Segmenter`` 只用於輸入提示。
"""

import unicodedata

_ZWJ = "‍"
_COMBINING_CATEGORIES = frozenset({"Mn", "Me", "Mc"})


def _in(c: str, ranges: tuple[tuple[int, int], ...]) -> bool:
    o = ord(c)
    return any(lo <= o <= hi for lo, hi in ranges)


_EXTENDER_RANGES = (
    (0xFE00, 0xFE0F),  # 變體選擇符
    (0xE0100, 0xE01EF),  # 變體選擇符補充
    (0x1F3FB, 0x1F3FF),  # 膚色修飾符
    (0xE0020, 0xE007F),  # 標籤字元
)
_REGIONAL_INDICATOR = ((0x1F1E6, 0x1F1FF),)
_HANGUL_L = ((0x1100, 0x115F), (0xA960, 0xA97C))
_HANGUL_V = ((0x1160, 0x11A7), (0xD7B0, 0xD7C6))
_HANGUL_T = ((0x11A8, 0x11FF), (0xD7CB, 0xD7FB))
_HANGUL_SYLLABLE = ((0xAC00, 0xD7A3),)


def _is_extender(c: str) -> bool:
    return unicodedata.category(c) in _COMBINING_CATEGORIES or _in(c, _EXTENDER_RANGES)


def _is_hangul_lv_syllable(c: str) -> bool:
    """預組韓文音節：LV 型（沒有尾音）後面可以再接 T。"""
    o = ord(c)
    return 0xAC00 <= o <= 0xD7A3 and (o - 0xAC00) % 28 == 0


def _cluster_end(text: str, start: int) -> int:
    """回傳從 start 開始的字素群的結束位置（不含）。"""
    n = len(text)
    c = text[start]
    i = start + 1

    # 規則 1：CR LF 一組；單獨的換行字元自成一群、不接任何字元
    if c == "\r":
        return i + 1 if i < n and text[i] == "\n" else i
    if c == "\n":
        return i

    # 規則 7：區域指示符兩兩成對
    if _in(c, _REGIONAL_INDICATOR):
        if i < n and _in(text[i], _REGIONAL_INDICATOR):
            i += 1
    # 規則 8：韓文字母
    elif _in(c, _HANGUL_L):
        while i < n and _in(text[i], _HANGUL_L):
            i += 1
        while i < n and _in(text[i], _HANGUL_V):
            i += 1
        while i < n and _in(text[i], _HANGUL_T):
            i += 1
    elif _in(c, _HANGUL_V):
        while i < n and _in(text[i], _HANGUL_V):
            i += 1
        while i < n and _in(text[i], _HANGUL_T):
            i += 1
    elif _is_hangul_lv_syllable(c) or _in(c, _HANGUL_SYLLABLE):
        if _is_hangul_lv_syllable(c):
            while i < n and _in(text[i], _HANGUL_V):
                i += 1
        while i < n and _in(text[i], _HANGUL_T):
            i += 1

    # 規則 2–6：後續的組合字元、變體選擇符、修飾符、標籤、ZWJ（及其後一個字元）
    while i < n:
        d = text[i]
        if _is_extender(d):
            i += 1
        elif d == _ZWJ:
            i += 1
            if i < n and text[i] not in "\r\n":
                i += 1  # ZWJ 後的下一個字元接在同一群
        else:
            break
    return i


def count_graphemes(text: str) -> int:
    """回傳 text 的擴充字素群數；空字串為 0。不拋例外。"""
    count = 0
    i = 0
    n = len(text)
    while i < n:
        i = _cluster_end(text, i)
        count += 1
    return count
