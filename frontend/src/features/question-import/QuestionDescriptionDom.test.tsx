/**
 * T043：把敘述顯示抽成共用元件 QuestionCellDescription 之後，老師匯入畫面的 DOM 輸出必須與
 * 子功能 2 補充（003）完全相同。這個檔案在抽出之前就以原本的實作寫成並通過，抽出之後仍須通過。
 */
import { screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { ImportSummary } from "../../api/types";
import { FakeWebSocket } from "../../test/fakeWebSocket";
import { renderWithSession } from "../../test/renderWithSession";
import { QuestionImportPanel } from "./QuestionImportPanel";

const SUMMARY: ImportSummary = {
  title: "範本",
  questionCount: 2,
  answerCellCount: 3,
  questions: [
    {
      number: "1",
      answerCells: ["學習單!G5", "學習單!G6"],
      answerCellDetails: [
        { cell: "學習單!G5", description: "第一行\n<b>粗</b> **粗** https://example.com", descriptionTruncated: false },
        { cell: "學習單!G6", description: "", descriptionTruncated: false },
      ],
    },
    {
      number: "2",
      answerCells: ["學習單!G8"],
      answerCellDetails: [{ cell: "學習單!G8", description: "很長的敘述", descriptionTruncated: true }],
    },
  ],
  layouts: [
    {
      sheetName: "學習單",
      headerRow: 4,
      numberColumn: "B",
      answerColumn: "G",
      descriptionColumn: "C",
      detectedBy: "HEADER",
    },
  ],
  importedAt: "2026-11-24T09:30:00Z",
};

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

// 逐字的 DOM 輸出（jsdom 序列化）。換行與標籤字元以文字節點呈現，所以 < > & 會被跳脫。
const EXPECTED_HTML =
  '<h4>題目敘述</h4>' +
  '<details open=""><summary>題號 1 的敘述</summary>' +
  '<div><p>第 1 格（學習單!G5）</p>' +
  '<p class="question-description" style="white-space: pre-wrap;">第一行\n&lt;b&gt;粗&lt;/b&gt; **粗** https://example.com</p></div>' +
  '<div><p>第 2 格（學習單!G6）</p><p>（無題目敘述）</p></div></details>' +
  '<details open=""><summary>題號 2 的敘述</summary>' +
  '<div><p>第 1 格（學習單!G8）</p>' +
  '<p class="question-description" style="white-space: pre-wrap;">很長的敘述</p>' +
  '<p>…（已截斷，只顯示前 500 字）</p></div></details>';

describe("老師匯入畫面的敘述 DOM（抽出共用元件前後必須相同）", () => {
  beforeEach(() => {
    FakeWebSocket.install();
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        if (url === "/api/questions/import-status")
          return json(200, {
            serviceAccount: { configured: true, email: "a@b.iam.gserviceaccount.com", setupHint: "x" },
            current: SUMMARY,
            importInProgress: false,
          });
        throw new Error(`未預期的請求：${url}`);
      }),
    );
  });
  afterEach(() => {
    FakeWebSocket.restore();
    vi.unstubAllGlobals();
  });

  it("題目敘述區塊的 innerHTML 與 003 的輸出逐字相同", async () => {
    renderWithSession(<QuestionImportPanel />, { role: "teacher" });
    const region = await screen.findByLabelText("題目敘述");
    expect(region.innerHTML).toBe(EXPECTED_HTML);
  });

  it("敘述段落是文字節點：沒有 b、a、script 元素", async () => {
    renderWithSession(<QuestionImportPanel />, { role: "teacher" });
    const region = await screen.findByLabelText("題目敘述");
    expect(region.querySelector("b, a, script")).toBeNull();
    expect(region.querySelector(".question-description")?.textContent).toBe(
      "第一行\n<b>粗</b> **粗** https://example.com",
    );
  });
});
