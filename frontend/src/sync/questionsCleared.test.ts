import { act, screen } from "@testing-library/react";
import { createElement } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { ImportSummary } from "../api/types";
import { QuestionImportPanel } from "../features/question-import/QuestionImportPanel";
import { useSession } from "../session/SessionProvider";
import { FakeWebSocket } from "../test/fakeWebSocket";
import { jsonResponse } from "../test/exportFixtures";
import { renderWithSession } from "../test/renderWithSession";
import { PhaseSyncClient } from "./PhaseSyncClient";

const SUMMARY: ImportSummary = {
  title: "上一場講義",
  questionCount: 1,
  answerCellCount: 1,
  questions: [{ number: "77", answerCells: ["學習單!G5"] }],
  layouts: [],
  importedAt: "2026-11-25T06:00:00Z",
};

const IMPORT_STATUS = {
  serviceAccount: { configured: true, email: "svc@example.iam.gserviceaccount.com", setupHint: "" },
  current: null,
  importInProgress: false,
};

function QuestionsProbe() {
  const { questions } = useSession();
  return createElement("p", { "data-testid": "probe" }, questions ? `題庫:${questions.title}` : "題庫:空");
}

describe("questions_updated 的 summary 為 null（重新開始，由 005 修訂子功能 2 契約）", () => {
  beforeEach(() => FakeWebSocket.install());
  afterEach(() => {
    FakeWebSocket.restore();
    vi.unstubAllGlobals();
  });

  it("PhaseSyncClient 收到 null 不拋錯，onQuestionsUpdated 收到 null", () => {
    const onQuestionsUpdated = vi.fn();
    const client = new PhaseSyncClient({ onQuestionsUpdated }, { url: "ws://test/ws" });
    client.connect("tok");
    FakeWebSocket.last.simulateOpen();
    expect(() =>
      FakeWebSocket.last.simulateMessage({ type: "questions_updated", summary: null }),
    ).not.toThrow();
    expect(onQuestionsUpdated).toHaveBeenCalledWith(null);
    client.close();
  });

  it("SessionProvider 的 questions 變為 null，匯入畫面不再顯示上一場題號", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => jsonResponse(200, IMPORT_STATUS)));
    renderWithSession(createElement("div", null, createElement(QuestionsProbe), createElement(QuestionImportPanel)), {
      role: "teacher",
      phase: "ENDED",
    });
    await screen.findByTestId("probe");

    act(() => {
      FakeWebSocket.last.simulateOpen();
      FakeWebSocket.last.simulateMessage({ type: "questions_updated", summary: SUMMARY });
    });
    expect(screen.getByTestId("probe")).toHaveTextContent("題庫:上一場講義");
    expect(await screen.findAllByText(/77/)).not.toHaveLength(0);

    act(() => {
      FakeWebSocket.last.simulateMessage({ type: "questions_updated", summary: null });
    });
    expect(screen.getByTestId("probe")).toHaveTextContent("題庫:空");
    expect(screen.queryByText(/77/)).toBeNull();
    expect(screen.queryByText("上一場講義")).toBeNull();
  });
});
