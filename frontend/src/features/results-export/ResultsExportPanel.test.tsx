import { act, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Phase, View } from "../../api/types";
import { jsonResponse, publishedTeacherView } from "../../test/exportFixtures";
import { FakeWebSocket } from "../../test/fakeWebSocket";
import { renderTeacher } from "../../test/viewHelpers";
import { TeacherConsole } from "../teacher-console/TeacherConsole";
import { ResultsExportPanel } from "./ResultsExportPanel";

const IMPORT_STATUS = {
  serviceAccount: { configured: true, email: "svc@example.iam.gserviceaccount.com", setupHint: "" },
  current: null,
  importInProgress: false,
};

describe("ResultsExportPanel（老師控制台）", () => {
  beforeEach(() => {
    FakeWebSocket.install();
    vi.stubGlobal("fetch", vi.fn(async () => jsonResponse(200, IMPORT_STATUS)));
  });
  afterEach(() => {
    FakeWebSocket.restore();
    vi.unstubAllGlobals();
  });

  it.each<Phase>(["PREPARING", "ANSWERING"])("%s 時不顯示匯出、寫回、重新開始", async (phase) => {
    renderTeacher(<ResultsExportPanel />, phase);
    await act(async () => {});
    expect(screen.queryByRole("button", { name: "匯出 CSV" })).toBeNull();
    expect(screen.queryByRole("button", { name: "重新開始" })).toBeNull();
  });

  it("已結束時：匯出 CSV 與寫回不可用，重新開始可用（M1）", async () => {
    renderTeacher(<ResultsExportPanel />, "ENDED");
    expect(await screen.findByRole("button", { name: "匯出 CSV" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "寫回 Guided Notes" })).toBeDisabled();
    await vi.waitFor(() => expect(screen.getByRole("button", { name: "重新開始" })).toBeEnabled());
  });

  it("結果已公布且 view 沒有 export 區塊：三個按鈕可用、不報錯", async () => {
    renderTeacher(<ResultsExportPanel />, "RESULT_PUBLISHED", publishedTeacherView());
    await vi.waitFor(() => expect(screen.getByRole("button", { name: "匯出 CSV" })).toBeEnabled());
    expect(screen.getByRole("button", { name: "寫回 Guided Notes" })).toBeEnabled();
    expect(screen.getByRole("button", { name: "重新開始" })).toBeEnabled();
  });

  it("view 為 null（尚未收到 view）時不報錯", async () => {
    renderTeacher(<ResultsExportPanel />, "RESULT_PUBLISHED");
    expect(await screen.findByRole("button", { name: "匯出 CSV" })).toBeInTheDocument();
  });

  it("export.csvExportedAt 有值時顯示「已於 hh:mm 匯出」（本機時間）", async () => {
    const iso = "2026-11-25T06:30:05Z";
    const d = new Date(iso);
    const hhmm = `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
    renderTeacher(
      <ResultsExportPanel />,
      "RESULT_PUBLISHED",
      publishedTeacherView({ csvExportedAt: iso, writeback: { inProgress: false, last: null } }),
    );
    expect(await screen.findByText(`已於 ${hhmm} 匯出`)).toBeInTheDocument();
  });
});

describe("TeacherConsole 與重新開始後的清空", () => {
  beforeEach(() => {
    FakeWebSocket.install();
    vi.stubGlobal("fetch", vi.fn(async () => jsonResponse(200, IMPORT_STATUS)));
  });
  afterEach(() => {
    FakeWebSocket.restore();
    vi.unstubAllGlobals();
  });

  it("重新開始的推送（summary 為 null、準備中）不會讓控制台報錯，且匯出區塊消失", async () => {
    renderTeacher(<TeacherConsole />, "RESULT_PUBLISHED", publishedTeacherView() as View);
    expect(await screen.findByRole("button", { name: "重新開始" })).toBeInTheDocument();

    act(() => {
      FakeWebSocket.last.simulateOpen();
      FakeWebSocket.last.simulateMessage({
        type: "phase_changed",
        phase: "PREPARING",
        changedAt: "2026-11-25T07:00:00Z",
      });
      FakeWebSocket.last.simulateMessage({ type: "questions_updated", summary: null });
      FakeWebSocket.last.simulateMessage({
        type: "view_updated",
        view: { role: "teacher", phase: "PREPARING" },
      });
    });
    expect(screen.queryByRole("button", { name: "重新開始" })).toBeNull();
    expect(screen.queryByRole("button", { name: "匯出 CSV" })).toBeNull();
    expect(screen.getByRole("heading", { name: "老師控制台" })).toBeInTheDocument();
  });
});
