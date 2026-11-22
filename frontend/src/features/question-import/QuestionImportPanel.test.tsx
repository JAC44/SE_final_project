import { act, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { ImportSummary } from "../../api/types";
import { FakeWebSocket } from "../../test/fakeWebSocket";
import { renderWithSession } from "../../test/renderWithSession";
import { QuestionImportPanel } from "./QuestionImportPanel";

const GROUP_SUMMARY: ImportSummary = {
  title: "計算機概論基礎 學習單",
  questionCount: 4,
  answerCellCount: 6,
  questions: [
    { number: "1", answerCells: ["學習單!G5", "學習單!G6"] },
    { number: "2", answerCells: ["學習單!G8", "學習單!G9"] },
    { number: "3", answerCells: ["學習單!G11"] },
    { number: "4", answerCells: ["學習單!G13"] },
  ],
  layouts: [
    { sheetName: "學習單", headerRow: 4, numberColumn: "B", answerColumn: "G", detectedBy: "HEADER" },
  ],
  importedAt: "2026-11-23T09:30:00Z",
};

const SINGLE_SUMMARY: ImportSummary = {
  title: "單題版",
  questionCount: 6,
  answerCellCount: 6,
  questions: ["1", "2", "3", "4", "5", "6"].map((n, i) => ({ number: n, answerCells: [`學習單!G${5 + i * 2}`] })),
  layouts: GROUP_SUMMARY.layouts,
  importedAt: "2026-11-23T09:31:00Z",
};

const STATUS = (current: ImportSummary | null) => ({
  serviceAccount: { configured: true, email: "importer@example.iam.gserviceaccount.com", setupHint: "請分享" },
  current,
  importInProgress: false,
});

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

type Handler = (init: RequestInit) => Response | Promise<Response>;

/** 依「方法 路徑」分派的 fetch 替身。 */
function mockApi(routes: Record<string, Handler>) {
  const fn = vi.fn(async (url: string, init: RequestInit = {}) => {
    const key = `${init.method ?? "GET"} ${url}`;
    const handler = routes[key];
    if (!handler) throw new Error(`未預期的請求：${key}`);
    return handler(init);
  });
  vi.stubGlobal("fetch", fn);
  return fn;
}

function setup() {
  return renderWithSession(<QuestionImportPanel />, { role: "teacher" });
}

async function submit(link = "https://docs.google.com/spreadsheets/d/abc/edit") {
  await userEvent.type(await screen.findByLabelText("試算表連結或 ID"), link);
  await userEvent.click(screen.getByRole("button", { name: /匯入/ }));
}

describe("QuestionImportPanel（US1 成功）", () => {
  beforeEach(() => FakeWebSocket.install());
  afterEach(() => {
    FakeWebSocket.restore();
    vi.unstubAllGlobals();
  });

  it("送出中按鈕停用；成功後顯示題數、作答格總數、題號與各題作答格數", async () => {
    let release!: (r: Response) => void;
    const pending = new Promise<Response>((resolve) => (release = resolve));
    const fetchMock = mockApi({
      "GET /api/questions/import-status": () => json(200, STATUS(null)),
      "POST /api/questions/import": () => pending,
    });
    setup();
    await submit("https://docs.google.com/spreadsheets/d/abc/edit");

    const button = screen.getByRole("button", { name: /匯入/ });
    await waitFor(() => expect(button).toBeDisabled());
    expect(screen.getByLabelText("試算表連結或 ID")).toBeDisabled();

    await act(async () => release(json(200, GROUP_SUMMARY)));

    expect(await screen.findByText("共 4 題、6 個作答格")).toBeInTheDocument();
    expect(screen.getByText("題號 1：2 個作答格")).toBeInTheDocument();
    expect(screen.getByText("題號 2：2 個作答格")).toBeInTheDocument();
    expect(screen.getByText("題號 3：1 個作答格")).toBeInTheDocument();
    expect(screen.getByText("題號 4：1 個作答格")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /匯入/ })).toBeEnabled();

    const post = fetchMock.mock.calls.find(([, init]) => init?.method === "POST")!;
    expect(post[0]).toBe("/api/questions/import");
    expect(JSON.parse(post[1]!.body as string)).toEqual({
      source: "https://docs.google.com/spreadsheets/d/abc/edit",
    });
    expect((post[1]!.headers as Record<string, string>).Authorization).toBe("Bearer t-token");
    expect(post[1]!.credentials).toBe("omit");
  });

  it("「辨識細節」預設收合，展開後顯示作答格位置、表頭列／題號欄／作答欄／辨識方式", async () => {
    mockApi({ "GET /api/questions/import-status": () => json(200, STATUS(GROUP_SUMMARY)) });
    const { container } = setup();
    await screen.findByText("共 4 題、6 個作答格");

    const details = container.querySelector("details")!;
    expect(details.open).toBe(false);
    expect(screen.getByText("學習單!G5、學習單!G6", { exact: false })).not.toBeVisible();

    await userEvent.click(screen.getByText("辨識細節"));
    expect(details.open).toBe(true);
    expect(screen.getByText("1：學習單!G5、學習單!G6")).toBeVisible();
    expect(screen.getByText("3：學習單!G11")).toBeVisible();
    const layout = screen.getByText(/學習單：表頭列 4/);
    expect(layout).toBeVisible();
    expect(layout).toHaveTextContent("題號欄 B");
    expect(layout).toHaveTextContent("作答欄 G");
    expect(layout).toHaveTextContent("辨識方式：依表頭文字");
  });

  it("備援辨識時顯示「無表頭列」與備援說明", async () => {
    const fallback: ImportSummary = {
      ...GROUP_SUMMARY,
      layouts: [{ sheetName: "練習", headerRow: null, numberColumn: "A", answerColumn: "D", detectedBy: "FALLBACK" }],
    };
    mockApi({ "GET /api/questions/import-status": () => json(200, STATUS(fallback)) });
    setup();
    await screen.findByText("共 4 題、6 個作答格");
    await userEvent.click(screen.getByText("辨識細節"));
    const layout = screen.getByText(/練習：無表頭列/);
    expect(layout).toHaveTextContent("備援規則");
  });

  it("進入畫面時以 import-status 的 current 顯示既有題庫", async () => {
    mockApi({ "GET /api/questions/import-status": () => json(200, STATUS(SINGLE_SUMMARY)) });
    setup();
    expect(await screen.findByText("共 6 題、6 個作答格")).toBeInTheDocument();
  });

  it("收到 questions_updated 後更新（其他老師分頁匯入）", async () => {
    mockApi({ "GET /api/questions/import-status": () => json(200, STATUS(GROUP_SUMMARY)) });
    setup();
    await screen.findByText("共 4 題、6 個作答格");
    act(() => {
      FakeWebSocket.last.simulateMessage({ type: "questions_updated", summary: SINGLE_SUMMARY });
    });
    expect(screen.getByText("共 6 題、6 個作答格")).toBeInTheDocument();
    expect(screen.queryByText("共 4 題、6 個作答格")).not.toBeInTheDocument();
  });

  it("再次匯入成功後以新題庫取代舊的", async () => {
    let calls = 0;
    mockApi({
      "GET /api/questions/import-status": () => json(200, STATUS(null)),
      "POST /api/questions/import": () => json(200, calls++ === 0 ? GROUP_SUMMARY : SINGLE_SUMMARY),
    });
    setup();
    await submit("a");
    await screen.findByText("共 4 題、6 個作答格");
    await userEvent.click(screen.getByRole("button", { name: /匯入/ }));
    expect(await screen.findByText("共 6 題、6 個作答格")).toBeInTheDocument();
  });
});

const EMAIL = "importer@example.iam.gserviceaccount.com";

describe("QuestionImportPanel（US3 服務帳戶 email 與未設定金鑰）", () => {
  beforeEach(() => FakeWebSocket.install());
  afterEach(() => {
    FakeWebSocket.restore();
    vi.unstubAllGlobals();
  });

  function stubClipboard(writeText: (text: string) => Promise<void>) {
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
  }

  afterEach(() => {
    Reflect.deleteProperty(navigator, "clipboard");
  });

  it("顯示服務帳戶 email 與分享說明", async () => {
    mockApi({ "GET /api/questions/import-status": () => json(200, STATUS(null)) });
    setup();
    expect(await screen.findByText(EMAIL)).toBeInTheDocument();
    expect(screen.getByText("請分享")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "複製" })).toBeInTheDocument();
  });

  it("按「複製」寫入剪貼簿並顯示「已複製」", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    stubClipboard(writeText);
    mockApi({ "GET /api/questions/import-status": () => json(200, STATUS(null)) });
    setup();
    await screen.findByText(EMAIL);
    await userEvent.click(screen.getByRole("button", { name: "複製" }));
    expect(writeText).toHaveBeenCalledWith(EMAIL);
    expect(await screen.findByText("已複製")).toBeInTheDocument();
  });

  it("複製失敗時選取 email 文字，讓老師手動複製", async () => {
    stubClipboard(vi.fn().mockRejectedValue(new Error("denied")));
    mockApi({ "GET /api/questions/import-status": () => json(200, STATUS(null)) });
    setup();
    await screen.findByText(EMAIL);
    await userEvent.click(screen.getByRole("button", { name: "複製" }));
    expect(await screen.findByText(/無法自動複製/)).toBeInTheDocument();
    expect(screen.queryByText("已複製")).not.toBeInTheDocument();
    expect(window.getSelection()?.toString()).toBe(EMAIL);
  });

  it("瀏覽器沒有剪貼簿 API 時同樣改為選取文字", async () => {
    mockApi({ "GET /api/questions/import-status": () => json(200, STATUS(null)) });
    setup();
    await screen.findByText(EMAIL);
    await userEvent.click(screen.getByRole("button", { name: "複製" }));
    expect(await screen.findByText(/無法自動複製/)).toBeInTheDocument();
    expect(window.getSelection()?.toString()).toBe(EMAIL);
  });

  it("configured:false 時顯示設定說明、匯入按鈕停用，且沒有複製按鈕", async () => {
    const hint =
      "尚未設定服務帳戶金鑰，無法匯入。請將金鑰檔放在 repo 以外的位置，設定環境變數 GOOGLE_APPLICATION_CREDENTIALS 為其路徑後重新啟動後端。（原因：金鑰檔不存在）";
    mockApi({
      "GET /api/questions/import-status": () =>
        json(200, {
          serviceAccount: { configured: false, email: null, setupHint: hint },
          current: null,
          importInProgress: false,
        }),
    });
    setup();
    expect(await screen.findByText(hint)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /匯入/ })).toBeDisabled();
    expect(screen.queryByRole("button", { name: "複製" })).not.toBeInTheDocument();
  });

  it("未設定金鑰時不會送出匯入要求", async () => {
    const fetchMock = mockApi({
      "GET /api/questions/import-status": () =>
        json(200, {
          serviceAccount: { configured: false, email: null, setupHint: "尚未設定服務帳戶金鑰，無法匯入。" },
          current: null,
          importInProgress: false,
        }),
    });
    setup();
    await screen.findByText(/尚未設定服務帳戶金鑰/);
    await userEvent.type(screen.getByLabelText("試算表連結或 ID"), "abc{enter}");
    expect(fetchMock.mock.calls.some(([, init]) => init?.method === "POST")).toBe(false);
  });
});

describe("QuestionImportPanel（US4 階段與同時匯入）", () => {
  beforeEach(() => FakeWebSocket.install());
  afterEach(() => {
    FakeWebSocket.restore();
    vi.unstubAllGlobals();
  });

  it.each(["ANSWERING", "ENDED", "RESULT_PUBLISHED"] as const)(
    "%s 時匯入按鈕停用並顯示原因",
    async (phase) => {
      mockApi({ "GET /api/questions/import-status": () => json(200, STATUS(null)) });
      renderWithSession(<QuestionImportPanel />, { role: "teacher", phase });
      await screen.findByText(EMAIL);
      await waitFor(() => expect(screen.getByRole("button", { name: /匯入/ })).toBeDisabled());
      expect(screen.getByText("只有在「準備中」才能匯入題目")).toBeInTheDocument();
    },
  );

  it("準備中不顯示停用原因，按鈕可用", async () => {
    mockApi({ "GET /api/questions/import-status": () => json(200, STATUS(null)) });
    setup();
    await screen.findByText(EMAIL);
    expect(screen.getByRole("button", { name: /匯入/ })).toBeEnabled();
    expect(screen.queryByText("只有在「準備中」才能匯入題目")).not.toBeInTheDocument();
  });

  it("階段變成搶答中時（phase_changed）按鈕立即停用", async () => {
    mockApi({ "GET /api/questions/import-status": () => json(200, STATUS(null)) });
    setup();
    await screen.findByText(EMAIL);
    act(() => {
      FakeWebSocket.last.simulateMessage({ type: "phase_changed", phase: "ANSWERING", changedAt: "2026-11-23T10:00:00Z" });
    });
    expect(screen.getByRole("button", { name: /匯入/ })).toBeDisabled();
  });

  it("收到 IMPORT_IN_PROGRESS 顯示「已有匯入正在進行，請稍候」，之後可再試", async () => {
    let n = 0;
    mockApi({
      "GET /api/questions/import-status": () => json(200, STATUS(null)),
      "POST /api/questions/import": () =>
        n++ === 0
          ? json(409, { error: { code: "IMPORT_IN_PROGRESS", message: "已有匯入正在進行，請稍候" } })
          : json(200, GROUP_SUMMARY),
    });
    setup();
    await submit();
    expect(await screen.findByRole("alert")).toHaveTextContent("已有匯入正在進行，請稍候");
    expect(screen.getByRole("button", { name: /匯入/ })).toBeEnabled();
    await userEvent.click(screen.getByRole("button", { name: /匯入/ }));
    expect(await screen.findByText("共 4 題、6 個作答格")).toBeInTheDocument();
  });

  it("PHASE_LOCKED 顯示匯入情境的訊息", async () => {
    mockApi({
      "GET /api/questions/import-status": () => json(200, STATUS(null)),
      "POST /api/questions/import": () =>
        json(409, { error: { code: "PHASE_LOCKED", message: "只有在「準備中」才能匯入題目", phase: "ANSWERING" } }),
    });
    setup();
    await submit();
    expect(await screen.findByRole("alert")).toHaveTextContent("只有在「準備中」才能匯入題目");
  });
});

describe("QuestionImportPanel（US2 錯誤）", () => {
  beforeEach(() => FakeWebSocket.install());
  afterEach(() => {
    FakeWebSocket.restore();
    vi.unstubAllGlobals();
  });

  const ERRORS: Array<[string, number, string]> = [
    ["INVALID_LINK", 422, "連結格式不正確，請貼上 Google 試算表的網址或試算表 ID"],
    ["SPREADSHEET_NOT_FOUND", 404, "找不到此試算表，請確認連結是否正確"],
    ["NOT_A_SPREADSHEET", 422, "此檔案不是 Google 試算表，請在 Google Sheets 中「檔案 → 另存為 Google 試算表」後，貼上新試算表的連結"],
    ["NO_ACCESS", 403, "沒有存取權限，請將試算表分享給服務帳戶並給予編輯權限"],
    ["EDIT_PERMISSION_REQUIRED", 403, "需要編輯權限，請將服務帳戶的權限改為「編輯者」"],
    ["NO_QUESTIONS_FOUND", 422, "找不到題號，請確認表單有「題號」與「作答」表頭，或題號欄有 1、Q1、第1題 這類題號"],
    ["CONTENT_MISMATCH", 422, "表單內容不符，無法匯入"],
    ["SHEETS_UNAVAILABLE", 503, "暫時無法連線到 Google Sheets，請稍後再試"],
    ["INTERNAL_ERROR", 500, "匯入時發生未預期的錯誤，請稍後再試"],
  ];

  it.each(ERRORS)("%s 顯示其訊息", async (code, status, message) => {
    mockApi({
      "GET /api/questions/import-status": () => json(200, STATUS(null)),
      "POST /api/questions/import": () => json(status, { error: { code, message } }),
    });
    setup();
    await submit();
    expect(await screen.findByRole("alert")).toHaveTextContent(message);
    expect(screen.getByRole("button", { name: /匯入/ })).toBeEnabled();
  });

  it("CONTENT_MISMATCH 逐條列出 details", async () => {
    const details = ["學習單!B7：題號 2 重複（另見 學習單!B5）", "學習單!B9：題號 4 沒有作答格"];
    mockApi({
      "GET /api/questions/import-status": () => json(200, STATUS(null)),
      "POST /api/questions/import": () =>
        json(422, { error: { code: "CONTENT_MISMATCH", message: "表單內容不符，無法匯入", details } }),
    });
    setup();
    await submit();
    const list = await screen.findByRole("list", { name: "錯誤細節" });
    const items = Array.from(list.querySelectorAll("li")).map((li) => li.textContent);
    expect(items).toEqual(details);
  });

  it.each([
    ["NO_ACCESS", "沒有存取權限，請將試算表分享給服務帳戶並給予編輯權限"],
    ["EDIT_PERMISSION_REQUIRED", "需要編輯權限，請將服務帳戶的權限改為「編輯者」"],
  ])("%s 顯示服務帳戶 email", async (code, message) => {
    mockApi({
      "GET /api/questions/import-status": () => json(200, STATUS(null)),
      "POST /api/questions/import": () =>
        json(403, { error: { code, message, serviceAccountEmail: "importer@example.iam.gserviceaccount.com" } }),
    });
    setup();
    await submit();
    await screen.findByRole("alert");
    // 一個是常駐的服務帳戶區塊，一個是錯誤區塊（「服務帳戶：」開頭）
    expect(screen.getAllByText("importer@example.iam.gserviceaccount.com")).toHaveLength(2);
    expect(screen.getByText(/^服務帳戶：/)).toHaveTextContent("importer@example.iam.gserviceaccount.com");
  });

  it("沒有 details 與 email 的錯誤不顯示空清單", async () => {
    mockApi({
      "GET /api/questions/import-status": () => json(200, STATUS(null)),
      "POST /api/questions/import": () =>
        json(404, { error: { code: "SPREADSHEET_NOT_FOUND", message: "找不到此試算表，請確認連結是否正確" } }),
    });
    setup();
    await submit();
    await screen.findByRole("alert");
    expect(screen.queryByRole("list", { name: "錯誤細節" })).not.toBeInTheDocument();
    expect(screen.queryByText(/服務帳戶：/)).not.toBeInTheDocument();
  });

  it("失敗後原本的摘要仍顯示", async () => {
    mockApi({
      "GET /api/questions/import-status": () => json(200, STATUS(SINGLE_SUMMARY)),
      "POST /api/questions/import": () =>
        json(422, { error: { code: "NO_QUESTIONS_FOUND", message: "找不到題號，請確認表單有「題號」與「作答」表頭，或題號欄有 1、Q1、第1題 這類題號" } }),
    });
    setup();
    await screen.findByText("共 6 題、6 個作答格");
    await submit();
    await screen.findByRole("alert");
    expect(screen.getByText("共 6 題、6 個作答格")).toBeInTheDocument();
    expect(screen.getByText("題號 6：1 個作答格")).toBeInTheDocument();
  });

  it("再次送出會清除上一次的錯誤", async () => {
    let n = 0;
    mockApi({
      "GET /api/questions/import-status": () => json(200, STATUS(null)),
      "POST /api/questions/import": () =>
        n++ === 0
          ? json(404, { error: { code: "SPREADSHEET_NOT_FOUND", message: "找不到此試算表，請確認連結是否正確" } })
          : json(200, GROUP_SUMMARY),
    });
    setup();
    await submit();
    await screen.findByRole("alert");
    await userEvent.click(screen.getByRole("button", { name: /匯入/ }));
    await screen.findByText("共 4 題、6 個作答格");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("網路失敗時顯示一般錯誤訊息", async () => {
    mockApi({
      "GET /api/questions/import-status": () => json(200, STATUS(null)),
      "POST /api/questions/import": () => {
        throw new TypeError("Failed to fetch");
      },
    });
    setup();
    await submit();
    expect(await screen.findByRole("alert")).toHaveTextContent("發生未預期的錯誤，請稍後再試");
  });
});
