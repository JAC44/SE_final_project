import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import source from "./QuestionImportPanel.tsx?raw";

describe("題目敘述只以純文字輸出（spec FR-007）", () => {
  it("元件原始碼不含 dangerouslySetInnerHTML 與 innerHTML", () => {
    expect(source).not.toContain("dangerouslySetInnerHTML");
    expect(source).not.toContain("innerHTML");
  });

  it("相依套件中沒有 Markdown 或 HTML 解析／清理套件", () => {
    const pkg = JSON.parse(readFileSync(join(process.cwd(), "package.json"), "utf-8")) as {
      dependencies?: Record<string, string>;
      devDependencies?: Record<string, string>;
    };
    const names = Object.keys({ ...pkg.dependencies, ...pkg.devDependencies });
    for (const banned of ["marked", "markdown-it", "react-markdown", "remark", "dompurify", "sanitize-html"]) {
      expect(names.filter((n) => n === banned || n.startsWith(`${banned}-`) || n.startsWith(`@${banned}/`))).toEqual([]);
    }
  });
});
