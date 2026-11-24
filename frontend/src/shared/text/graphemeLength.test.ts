import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { graphemeLength } from "./graphemeLength";

interface Case {
  name: string;
  text?: string;
  repeat?: Array<{ text: string; count: number }>;
  expected: number;
}

// 與後端 pytest 讀同一份案例檔（backend/tests/fixtures/grapheme_cases.json）
const CASES_FILE = join(process.cwd(), "..", "backend", "tests", "fixtures", "grapheme_cases.json");
const cases = JSON.parse(readFileSync(CASES_FILE, "utf-8")) as Case[];

function textOf(c: Case): string {
  if (c.repeat) return c.repeat.map((p) => p.text.repeat(p.count)).join("");
  return c.text ?? "";
}

describe("graphemeLength 與後端共用同一份案例", () => {
  it("案例檔含契約列出的全部案例", () => {
    expect(cases.length).toBeGreaterThanOrEqual(17);
    expect(new Set(cases.map((c) => c.name)).size).toBe(cases.length);
  });

  it.each(cases.map((c) => [c.name, c] as const))("%s", (_name, c) => {
    expect(graphemeLength(textOf(c))).toBe(c.expected);
  });

  it("空字串為 0", () => {
    expect(graphemeLength("")).toBe(0);
  });

  it("使用瀏覽器內建的 Intl.Segmenter（不新增套件）", () => {
    expect(typeof Intl.Segmenter).toBe("function");
  });
});
