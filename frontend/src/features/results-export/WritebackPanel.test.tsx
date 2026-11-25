import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { ExportBlock, WritebackPlan, WritebackResult } from "../../api/types";
import {
  callsTo,
  jsonResponse,
  publishedTeacherView,
  routeFetch,
  samplePlan,
  sampleResult,
} from "../../test/exportFixtures";
import { FakeWebSocket } from "../../test/fakeWebSocket";
import { pushView, renderTeacher } from "../../test/viewHelpers";
import { WritebackPanel } from "./WritebackPanel";

const PLAN = "GET /api/writeback/plan";
const WRITE = "POST /api/writeback";

const writeButton = () => screen.findByRole("button", { name: "寫回 Guided Notes" });

function exportBlock(last: WritebackResult | null, inProgress = false): ExportBlock {
  return { csvExportedAt: null, writeback: { inProgress, last } };
}

async function renderPanel(block?: ExportBlock) {
  renderTeacher(<WritebackPanel />, "RESULT_PUBLISHED", publishedTeacherView(block));
  const btn = await writeButton();
  await vi.waitFor(() => expect(btn).toBeEnabled());
  return btn;
}

function routes(plan: WritebackPlan, result?: WritebackResult | (() => Response)) {
  return routeFetch({
    [PLAN]: () => jsonResponse(200, plan),
    [WRITE]: () =>
      typeof result === "function"
        ? result()
        : jsonResponse(200, result ?? sampleResult()),
  });
}

async function openDialog(btn: HTMLElement) {
  await userEvent.click(btn);
  return screen.findByRole("dialog");
}

describe("WritebackPanel", () => {
  beforeEach(() => FakeWebSocket.install());
  afterEach(() => {
    FakeWebSocket.restore();
    vi.unstubAllGlobals();
  });

  it("按下先取得計畫並顯示確認畫面：將寫入的格、將被覆蓋的格與目前內容、不寫入的題號；尚未 POST", async () => {
    const fetchMock = routes(samplePlan());
    const dialog = await openDialog(await renderPanel());

    expect(dialog).toHaveTextContent("學習單!G5");
    expect(dialog).toHaveTextContent("CPU");
    expect(dialog).toHaveTextContent("學習單!G6");
    expect(dialog).toHaveTextContent("作業系統");
    // 將被覆蓋的格與目前內容
    expect(dialog).toHaveTextContent("（1）");
    expect(dialog).toHaveTextContent(/覆蓋/);
    // 無人答對、不寫入
    expect(dialog).toHaveTextContent("無人答對");
    expect(dialog).toHaveTextContent("4");
    expect(callsTo(fetchMock, "GET", "/api/writeback/plan")).toHaveLength(1);
    expect(callsTo(fetchMock, "POST", "/api/writeback")).toHaveLength(0);
    const init = callsTo(fetchMock, "GET", "/api/writeback/plan")[0][1] as { headers: Record<string, string> };
    expect(init.headers.Authorization).toBe("Bearer t-token");
  });

  it("取消不送 POST，提示關閉", async () => {
    const fetchMock = routes(samplePlan());
    const dialog = await openDialog(await renderPanel());
    await userEvent.click(within(dialog).getByRole("button", { name: "取消" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(callsTo(fetchMock, "POST", "/api/writeback")).toHaveLength(0);
  });

  it("確認後才 POST，成功顯示「已寫回 n 題、m 個儲存格」", async () => {
    const fetchMock = routes(samplePlan(), sampleResult());
    const dialog = await openDialog(await renderPanel());
    await userEvent.click(within(dialog).getByRole("button", { name: "確認寫回" }));

    expect(await screen.findByText("已寫回 2 題、3 個儲存格")).toBeInTheDocument();
    expect(callsTo(fetchMock, "POST", "/api/writeback")).toHaveLength(1);
    const init = callsTo(fetchMock, "POST", "/api/writeback")[0][1] as { headers: Record<string, string> };
    expect(init.headers.Authorization).toBe("Bearer t-token");
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("計畫的 lastWrittenAt 不為 null 時，確認畫面顯示「已於 hh:mm 寫回過」（本機時間）", async () => {
    const iso = "2026-11-25T06:30:00Z";
    const d = new Date(iso);
    const hhmm = `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
    routes(samplePlan({ lastWrittenAt: iso }));
    const dialog = await openDialog(await renderPanel());
    expect(dialog).toHaveTextContent(`已於 ${hhmm} 寫回過`);
  });

  it("lastWrittenAt 為 null 時不顯示「寫回過」", async () => {
    routes(samplePlan({ lastWrittenAt: null }));
    const dialog = await openDialog(await renderPanel());
    expect(dialog).not.toHaveTextContent("寫回過");
  });

  it("計畫讀取失敗（readError）時仍顯示計畫與錯誤訊息", async () => {
    routes(
      samplePlan({
        readError: { code: "SHEETS_UNAVAILABLE", message: "暫時無法連線到 Google Sheets" },
        cells: [
          { questionNumber: "1", cellIndex: 1, location: "學習單!G5", answer: "CPU", currentText: null },
        ],
        overwriteCount: 0,
      }),
    );
    const dialog = await openDialog(await renderPanel());
    expect(dialog).toHaveTextContent("暫時無法連線到 Google Sheets");
    expect(dialog).toHaveTextContent("學習單!G5");
  });

  it("FAILED + LAYOUT_CHANGED 列出不符的題號與原因", async () => {
    routes(
      samplePlan(),
      sampleResult({
        status: "FAILED",
        writtenCells: [],
        unwrittenCells: ["學習單!G5", "學習單!G6", "學習單!G8"],
        errorCode: "LAYOUT_CHANGED",
        message: "試算表版面已改變，未寫入任何儲存格。請恢復版面後再試",
        mismatches: [{ questionNumber: "2", reason: "題號位置改變" }],
      }),
    );
    const dialog = await openDialog(await renderPanel());
    await userEvent.click(within(dialog).getByRole("button", { name: "確認寫回" }));

    const result = await screen.findByRole("region", { name: "寫回結果" });
    expect(result).toHaveTextContent("試算表版面已改變，未寫入任何儲存格");
    expect(result).toHaveTextContent("題號 2");
    expect(result).toHaveTextContent("題號位置改變");
    expect(result).not.toHaveTextContent("已寫回 ");
  });

  it("FAILED + EDIT_PERMISSION_REQUIRED 顯示服務帳戶 email", async () => {
    routes(
      samplePlan(),
      sampleResult({
        status: "FAILED",
        writtenCells: [],
        unwrittenCells: ["學習單!G5", "學習單!G6", "學習單!G8"],
        errorCode: "EDIT_PERMISSION_REQUIRED",
        message: "需要編輯權限，請將服務帳戶的權限改為「編輯者」；未寫入任何儲存格",
        serviceAccountEmail: "svc@proj.iam.gserviceaccount.com",
      }),
    );
    const dialog = await openDialog(await renderPanel());
    await userEvent.click(within(dialog).getByRole("button", { name: "確認寫回" }));
    const result = await screen.findByRole("region", { name: "寫回結果" });
    expect(result).toHaveTextContent("需要編輯權限");
    expect(result).toHaveTextContent("svc@proj.iam.gserviceaccount.com");
  });

  it("INTERRUPTED 同時列出已確認寫入與未確認的格子，並提示再寫回一次", async () => {
    routes(
      samplePlan(),
      sampleResult({
        status: "INTERRUPTED",
        writtenCells: ["學習單!G5"],
        unwrittenCells: ["學習單!G6", "學習單!G8"],
        errorCode: "WRITE_INTERRUPTED",
        message: "寫入過程中斷，無法確認全部完成。已確認寫入 1 格、未確認 2 格，請再按一次寫回",
      }),
    );
    const dialog = await openDialog(await renderPanel());
    await userEvent.click(within(dialog).getByRole("button", { name: "確認寫回" }));

    const result = await screen.findByRole("region", { name: "寫回結果" });
    const confirmed = within(result).getByRole("list", { name: "已確認寫入" });
    const unconfirmed = within(result).getByRole("list", { name: "未確認" });
    expect(confirmed).toHaveTextContent("學習單!G5");
    expect(confirmed).not.toHaveTextContent("學習單!G6");
    expect(unconfirmed).toHaveTextContent("學習單!G6");
    expect(unconfirmed).toHaveTextContent("學習單!G8");
    expect(result).toHaveTextContent("再按一次寫回");
    expect(result).not.toHaveTextContent("已寫回 2 題");
  });

  it("WRITEBACK_INTERNAL_ERROR（HTTP 500）顯示訊息；老師 view 推來的 INTERRUPTED 結果列出全部未確認的格", async () => {
    routes(
      samplePlan(),
      () =>
        jsonResponse(500, {
          error: { code: "WRITEBACK_INTERNAL_ERROR", message: "寫回時發生未預期的錯誤，未確認是否已寫入" },
        }),
    );
    const dialog = await openDialog(await renderPanel());
    await userEvent.click(within(dialog).getByRole("button", { name: "確認寫回" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("未確認是否已寫入");

    pushView(
      publishedTeacherView(
        exportBlock(
          sampleResult({
            status: "INTERRUPTED",
            writtenCells: [],
            unwrittenCells: ["學習單!G5", "學習單!G6", "學習單!G8"],
            errorCode: "WRITEBACK_INTERNAL_ERROR",
            message: "寫回時發生未預期的錯誤，未確認是否已寫入",
          }),
        ),
      ),
    );
    const result = await screen.findByRole("region", { name: "寫回結果" });
    expect(within(result).getByRole("list", { name: "未確認" })).toHaveTextContent("學習單!G8");
    expect(result).toHaveTextContent("再按一次寫回");
  });

  it("WRITEBACK_IN_PROGRESS（409）顯示訊息", async () => {
    routes(samplePlan(), () =>
      jsonResponse(409, { error: { code: "WRITEBACK_IN_PROGRESS", message: "已有寫回正在進行，請稍候" } }),
    );
    const dialog = await openDialog(await renderPanel());
    await userEvent.click(within(dialog).getByRole("button", { name: "確認寫回" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("已有寫回正在進行，請稍候");
  });

  it("寫回進行中（view.export.writeback.inProgress）顯示「寫回中」並停用按鈕", async () => {
    routes(samplePlan());
    renderTeacher(<WritebackPanel />, "RESULT_PUBLISHED", publishedTeacherView(exportBlock(null, true)));
    expect(await screen.findByText("寫回中")).toBeInTheDocument();
    expect(await writeButton()).toBeDisabled();
  });

  it("其他老師分頁寫回完成後，收到 view 更新即顯示相同結果（不需本分頁操作）", async () => {
    routes(samplePlan());
    await renderPanel();
    expect(screen.queryByRole("region", { name: "寫回結果" })).toBeNull();

    pushView(publishedTeacherView(exportBlock(sampleResult(), false)));
    const result = await screen.findByRole("region", { name: "寫回結果" });
    expect(result).toHaveTextContent("已寫回 2 題、3 個儲存格");
  });

  it("view 沒有 export 區塊時視為預設值：不報錯、可寫回、沒有結果、沒有「寫回中」", async () => {
    routes(samplePlan());
    await renderPanel(undefined);
    expect(screen.queryByRole("region", { name: "寫回結果" })).toBeNull();
    expect(screen.queryByText("寫回中")).toBeNull();
  });

  it("答案與目前內容一律以純文字顯示（不當成 HTML）", async () => {
    routes(samplePlan());
    const dialog = await openDialog(await renderPanel());
    expect(dialog).toHaveTextContent("<b>粗體</b>");
    expect(dialog.querySelector("b")).toBeNull();
  });
});
