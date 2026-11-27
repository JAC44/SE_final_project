import { screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import type { Phase, View } from "../../api/types";
import { StudentEntry } from "../../App";
import { FakeWebSocket } from "../../test/fakeWebSocket";
import { question, renderStudent, resultView, submission } from "../../test/viewHelpers";
import studentPage from "../student-activity/StudentActivityPage.tsx?raw";
import answeringView from "../student-activity/AnsweringView.tsx?raw";
import awaiting from "../student-activity/AwaitingConfirmation.tsx?raw";
import joinPage from "../student-join/StudentJoinPage.tsx?raw";
import publishedResults from "../../shared/components/PublishedResults.tsx?raw";

const VIEWS: Array<[Phase, View]> = [
  ["PREPARING", { role: "student", phase: "PREPARING", group: "Group1" }],
  [
    "ANSWERING",
    {
      role: "student",
      phase: "ANSWERING",
      group: "Group1",
      questions: [question("1", ["敘述"])],
      ownSubmissions: [],
    },
  ],
  ["ENDED", { role: "student", phase: "ENDED", group: "Group1", awaitingConfirmation: true }],
  [
    "RESULT_PUBLISHED",
    {
      role: "student",
      phase: "RESULT_PUBLISHED",
      group: "Group1",
      results: [
        resultView(question("1", ["敘述"]), { kind: "WINNER", winnerGroup: "Group1" }, [
          submission("Group1", 1, ["答案"]),
        ]),
      ],
    },
  ],
];

describe("學生端在任何階段都沒有匯出、寫回、重新開始的元件或資料", () => {
  beforeEach(() => FakeWebSocket.install());
  afterEach(() => FakeWebSocket.restore());

  it.each(VIEWS)("%s 的學生畫面沒有相關按鈕或文字", async (phase, view) => {
    renderStudent(<StudentEntry />, "Group1", phase, view);
    await screen.findByTestId("student-group");

    expect(screen.queryByRole("button", { name: /匯出|寫回|重新開始|CSV/i })).toBeNull();
    expect(screen.queryByRole("dialog")).toBeNull();
    const text = document.body.textContent ?? "";
    for (const banned of ["匯出", "寫回", "重新開始", "CSV", "Guided Notes"]) {
      expect(text).not.toContain(banned);
    }
  });

  it("學生端原始碼沒有引用 results-export 功能", () => {
    for (const source of [studentPage, answeringView, awaiting, joinPage, publishedResults]) {
      expect(source).not.toContain("results-export");
      expect(source).not.toContain("RestartButton");
      expect(source).not.toContain("ExportCsvButton");
      expect(source).not.toContain("WritebackPanel");
      expect(source).not.toContain("ResultsExportPanel");
    }
  });
});
