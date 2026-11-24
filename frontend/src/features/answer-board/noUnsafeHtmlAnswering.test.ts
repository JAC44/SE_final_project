import { describe, expect, it } from "vitest";
import answerBoard from "./AnswerBoard.tsx?raw";
import resultPanel from "./ResultConfirmationPanel.tsx?raw";
import answeringView from "../student-activity/AnsweringView.tsx?raw";
import awaiting from "../student-activity/AwaitingConfirmation.tsx?raw";
import studentPage from "../student-activity/StudentActivityPage.tsx?raw";
import cellDescription from "../../shared/components/QuestionCellDescription.tsx?raw";
import publishedResults from "../../shared/components/PublishedResults.tsx?raw";
import graphemeLength from "../../shared/text/graphemeLength.ts?raw";

// 子功能 3＋4 新增或擴充的畫面原始碼（不修改子功能 2 補充的 noUnsafeHtml.test.ts）
const SOURCES: Record<string, string> = {
  "AnswerBoard.tsx": answerBoard,
  "ResultConfirmationPanel.tsx": resultPanel,
  "AnsweringView.tsx": answeringView,
  "AwaitingConfirmation.tsx": awaiting,
  "StudentActivityPage.tsx": studentPage,
  "QuestionCellDescription.tsx": cellDescription,
  "PublishedResults.tsx": publishedResults,
  "graphemeLength.ts": graphemeLength,
};

describe("作答、作答狀況與公布結果的畫面只以純文字輸出（spec FR-005）", () => {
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

  it("沒有使用 DOMParser 或 insertAdjacentHTML 這類把字串當 HTML 的 API", () => {
    for (const source of Object.values(SOURCES)) {
      expect(source).not.toContain("DOMParser");
      expect(source).not.toContain("insertAdjacentHTML");
      expect(source).not.toContain("createContextualFragment");
    }
  });
});
