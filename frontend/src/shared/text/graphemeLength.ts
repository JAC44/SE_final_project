// 以瀏覽器內建的 Intl.Segmenter 計算「畫面上看到的字數」（擴充字素群）。
// 只用於輸入時的提示；最終的上限檢查在伺服器（research R4），兩邊共用 backend/tests/fixtures/grapheme_cases.json。
const segmenter = new Intl.Segmenter(undefined, { granularity: "grapheme" });

export function graphemeLength(text: string): number {
  let count = 0;
  for (const _segment of segmenter.segment(text)) {
    void _segment;
    count += 1;
  }
  return count;
}
