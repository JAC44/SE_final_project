import { describe, expect, it } from "vitest";
import downloadFilename from "./downloadFilename.ts?raw";
import exportCsvButton from "./ExportCsvButton.tsx?raw";
import restartButton from "./RestartButton.tsx?raw";
import resultsExportPanel from "./ResultsExportPanel.tsx?raw";
import writebackPanel from "./WritebackPanel.tsx?raw";
import writebackPlanDialog from "./WritebackPlanDialog.tsx?raw";

// 子功能 5 新增的畫面與工具原始碼（不修改既有的 noUnsafeHtml*.test.ts）
const SOURCES: Record<string, string> = {
  "downloadFilename.ts": downloadFilename,
  "ExportCsvButton.tsx": exportCsvButton,
  "RestartButton.tsx": restartButton,
  "ResultsExportPanel.tsx": resultsExportPanel,
  "WritebackPanel.tsx": writebackPanel,
  "WritebackPlanDialog.tsx": writebackPlanDialog,
};

describe("匯出、寫回與重新開始的畫面只以純文字輸出、不使用瀏覽器儲存", () => {
  it.each(Object.entries(SOURCES))("%s 不含 dangerouslySetInnerHTML 與 innerHTML", (_name, source) => {
    expect(source.length).toBeGreaterThan(0);
    expect(source).not.toContain("dangerouslySetInnerHTML");
    expect(source).not.toContain("innerHTML");
  });

  it.each(Object.entries(SOURCES))("%s 不使用 Cookie 或任何瀏覽器儲存", (_name, source) => {
    for (const banned of ["localStorage", "sessionStorage", "indexedDB", "document.cookie"]) {
      expect(source).not.toContain(banned);
    }
  });

  it("下載不使用會把 token 帶進網址的做法", () => {
    for (const source of Object.values(SOURCES)) {
      expect(source).not.toMatch(/token=/i);
      expect(source).not.toContain("window.open");
      expect(source).not.toContain("location.href");
      expect(source).not.toContain("location.assign");
    }
  });
});
