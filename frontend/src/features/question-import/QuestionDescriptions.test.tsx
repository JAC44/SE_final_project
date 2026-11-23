import { act, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { ImportSummary } from "../../api/types";
import { FakeWebSocket } from "../../test/fakeWebSocket";
import { renderWithSession } from "../../test/renderWithSession";
import { QuestionImportPanel } from "./QuestionImportPanel";

const LAYOUT = {
  sheetName: "學習單",
  headerRow: 4,
  numberColumn: "B",
  answerColumn: "G",
  descriptionColumn: "C",
  detectedBy: "HEADER" as const,
};

const DESC_G5 = "根據文章第一段，小明升級的電腦「大腦」硬體，其英文簡稱是什麼？";
const DESC_G6 = "而他安裝的 Windows 負責管理電腦的軟硬體資源，這種系統軟體統稱為什麼？";

const SUMMARY: ImportSummary = {
  title: "計算機概論基礎 學習單",
  questionCount: 2,
  answerCellCount: 3,
  questions: [
    {
      number: "1",
      answerCells: ["學習單!G5", "學習單!G6"],
      answerCellDetails: [
        { cell: "學習單!G5", description: DESC_G5, descriptionTruncated: false },
        { cell: "學習單!G6", description: DESC_G6, descriptionTruncated: false },
      ],
    },
    {
      number: "2",
      answerCells: ["學習單!G8"],
      answerCellDetails: [{ cell: "學習單!G8", description: "", descriptionTruncated: false }],
    },
  ],
  layouts: [LAYOUT],
  importedAt: "2026-11-23T09:30:00Z",
};

const STATUS = (current: ImportSummary | null) => ({
  serviceAccount: { configured: true, email: "importer@example.iam.gserviceaccount.com", setupHint: "請分享" },
  current,
  importInProgress: false,
});

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

function mockStatus(current: unknown) {
  const fn = vi.fn(async (url: string, init: RequestInit = {}) => {
    const key = `${init.method ?? "GET"} ${url}`;
    if (key === "GET /api/questions/import-status") return json(200, STATUS(current as ImportSummary | null));
    throw new Error(`未預期的請求：${key}`);
  });
  vi.stubGlobal("fetch", fn);
  return fn;
}

async function setup(current: unknown = SUMMARY) {
  mockStatus(current);
  const view = renderWithSession(<QuestionImportPanel />, { role: "teacher" });
  await screen.findByRole("heading", { level: 3 });
  return view;
}

function region() {
  return screen.getByLabelText("題目敘述");
}

describe("題目敘述區塊（US2）", () => {
  beforeEach(() => FakeWebSocket.install());
  afterEach(() => {
    FakeWebSocket.restore();
    vi.unstubAllGlobals();
  });

  it("有「題目敘述」區塊，每題一個預設展開的 details，summary 為「題號 {n} 的敘述」", async () => {
    await setup();
    const details = Array.from(region().querySelectorAll("details"));
    expect(details).toHaveLength(2);
    expect(details.every((d) => d.open)).toBe(true);
    expect(details.map((d) => d.querySelector("summary")?.textContent)).toEqual([
      "題號 1 的敘述",
      "題號 2 的敘述",
    ]);
  });

  it("點擊 summary 可收合，再點展開", async () => {
    await setup();
    const first = region().querySelectorAll("details")[0];
    await userEvent.click(within(region()).getByText("題號 1 的敘述"));
    expect(first.open).toBe(false);
    await userEvent.click(within(region()).getByText("題號 1 的敘述"));
    expect(first.open).toBe(true);
  });

  it("依題內順序顯示「第 i 格（工作表!儲存格）」與各自的敘述", async () => {
    await setup();
    const first = region().querySelectorAll("details")[0];
    const text = first.textContent ?? "";
    expect(text.indexOf("第 1 格（學習單!G5）")).toBeGreaterThanOrEqual(0);
    expect(text.indexOf("第 2 格（學習單!G6）")).toBeGreaterThan(text.indexOf("第 1 格（學習單!G5）"));
    expect(within(region()).getByText(DESC_G5)).toBeInTheDocument();
    expect(within(region()).getByText(DESC_G6)).toBeInTheDocument();
    expect(text.indexOf(DESC_G6)).toBeGreaterThan(text.indexOf(DESC_G5));
  });

  it("description 為空字串顯示「（無題目敘述）」", async () => {
    await setup();
    const second = region().querySelectorAll("details")[1];
    expect(second).toHaveTextContent("第 1 格（學習單!G8）");
    expect(second).toHaveTextContent("（無題目敘述）");
  });

  it("缺少 answerCellDetails（舊版資料）時視同沒有敘述，不報錯", async () => {
    const legacy = {
      ...SUMMARY,
      questions: SUMMARY.questions.map(({ number, answerCells }) => ({ number, answerCells })),
      layouts: [{ sheetName: "學習單", headerRow: 4, numberColumn: "B", answerColumn: "G", detectedBy: "HEADER" }],
    };
    await setup(legacy);
    const details = region().querySelectorAll("details");
    expect(details).toHaveLength(2);
    expect(region().textContent?.match(/（無題目敘述）/g)).toHaveLength(3);
    expect(details[0]).toHaveTextContent("第 1 格（學習單!G5）");
    expect(details[0]).toHaveTextContent("第 2 格（學習單!G6）");
  });

  it("「辨識細節」的版面說明含「敘述欄 C」；沒有或為 null 時含「未找到敘述欄」", async () => {
    const { unmount } = await setup();
    await userEvent.click(screen.getByText("辨識細節"));
    const layout = screen.getByText(/學習單：表頭列 4/);
    expect(layout).toHaveTextContent("題號欄 B、作答欄 G");
    expect(layout).toHaveTextContent("敘述欄 C");
    expect(layout).not.toHaveTextContent("未找到敘述欄");
    unmount();
    vi.unstubAllGlobals();

    for (const descriptionColumn of [null, undefined]) {
      const layouts = [{ ...LAYOUT, descriptionColumn }];
      const view = await setup({ ...SUMMARY, layouts });
      await userEvent.click(screen.getByText("辨識細節"));
      const text = screen.getByText(/學習單：表頭列 4/);
      expect(text).toHaveTextContent("未找到敘述欄");
      expect(text).not.toHaveTextContent("敘述欄 C");
      view.unmount();
      vi.unstubAllGlobals();
    }
  });

  it("原有的題號清單與辨識細節文字不變", async () => {
    await setup();
    expect(screen.getByText("共 2 題、3 個作答格")).toBeInTheDocument();
    expect(screen.getByText("題號 1：2 個作答格")).toBeInTheDocument();
    await userEvent.click(screen.getByText("辨識細節"));
    expect(screen.getByText("1：學習單!G5、學習單!G6")).toBeVisible();
    expect(screen.getByText(/辨識方式：依表頭文字/)).toBeVisible();
  });

  it("收到 questions_updated 後畫面更新為新敘述", async () => {
    await setup();
    expect(within(region()).getByText(DESC_G5)).toBeInTheDocument();
    const updated: ImportSummary = {
      ...SUMMARY,
      title: "新版",
      questions: [
        {
          number: "1",
          answerCells: ["學習單!G5"],
          answerCellDetails: [{ cell: "學習單!G5", description: "更新後的敘述", descriptionTruncated: false }],
        },
      ],
    };
    act(() => {
      FakeWebSocket.last.simulateMessage({ type: "questions_updated", summary: updated });
    });
    expect(within(region()).getByText("更新後的敘述")).toBeInTheDocument();
    expect(screen.queryByText(DESC_G5)).not.toBeInTheDocument();
    expect(region().querySelectorAll("details")).toHaveLength(1);
  });

  it("收合狀態不寫入任何瀏覽器儲存", async () => {
    const spies = [
      vi.spyOn(Storage.prototype, "setItem"),
      vi.spyOn(Storage.prototype, "getItem"),
      vi.spyOn(Storage.prototype, "removeItem"),
      vi.spyOn(Document.prototype, "cookie", "get"),
      vi.spyOn(Document.prototype, "cookie", "set"),
    ];
    const indexedDbOpen = vi.fn();
    Object.defineProperty(globalThis, "indexedDB", { value: { open: indexedDbOpen }, configurable: true });
    try {
      await setup();
      await userEvent.click(within(region()).getByText("題號 1 的敘述"));
      await userEvent.click(within(region()).getByText("題號 1 的敘述"));
      for (const spy of spies) expect(spy).not.toHaveBeenCalled();
      expect(indexedDbOpen).not.toHaveBeenCalled();
    } finally {
      spies.forEach((s) => s.mockRestore());
      Reflect.deleteProperty(globalThis, "indexedDB");
    }
  });
});

// ---- US3：純文字安全顯示 ----

const UNSAFE = [
  "<script>alert(1)</script>",
  "<b>粗體</b>",
  "**粗體**",
  "# 標題",
  "[連結](https://example.com)",
  "https://example.com",
];

function summaryOf(descriptions: Array<{ description: string; truncated?: boolean }>): ImportSummary {
  return {
    ...SUMMARY,
    questionCount: 1,
    answerCellCount: descriptions.length,
    questions: [
      {
        number: "1",
        answerCells: descriptions.map((_, i) => `學習單!G${5 + i}`),
        answerCellDetails: descriptions.map((d, i) => ({
          cell: `學習單!G${5 + i}`,
          description: d.description,
          descriptionTruncated: d.truncated ?? false,
        })),
      },
    ],
  };
}

describe("題目敘述純文字顯示（US3）", () => {
  beforeEach(() => FakeWebSocket.install());
  afterEach(() => {
    FakeWebSocket.restore();
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it.each(UNSAFE)("以完全相同的文字顯示：%s", async (payload) => {
    const alert = vi.spyOn(window, "alert").mockImplementation(() => {});
    await setup(summaryOf([{ description: payload }]));
    expect(within(region()).getByText(payload)).toBeInTheDocument();
    expect(alert).not.toHaveBeenCalled();
  });

  it("六種內容一起出現時：區塊內沒有任何被渲染的元素，也沒有彈出視窗", async () => {
    const alert = vi.spyOn(window, "alert").mockImplementation(() => {});
    await setup(summaryOf(UNSAFE.map((description) => ({ description }))));
    for (const payload of UNSAFE) expect(within(region()).getByText(payload)).toBeInTheDocument();
    expect(region().querySelector("script, b, strong, em, h1, a, img")).toBeNull();
    expect(alert).not.toHaveBeenCalled();
  });

  it("換行保留：textContent 含 \\n，且樣式為 pre-wrap", async () => {
    await setup(summaryOf([{ description: "第一行\n第二行" }]));
    const el = Array.from(region().querySelectorAll<HTMLElement>(".question-description")).find((e) =>
      e.textContent?.includes("第一行"),
    )!;
    expect(el.textContent).toBe("第一行\n第二行");
    expect(getComputedStyle(el).whiteSpace).toBe("pre-wrap");
    expect(el.querySelector("br")).toBeNull();
  });

  it("descriptionTruncated 為 true 時顯示截斷標示，false 時不顯示", async () => {
    const { unmount } = await setup(summaryOf([{ description: "字".repeat(500), truncated: true }]));
    expect(within(region()).getByText("…（已截斷，只顯示前 500 字）")).toBeInTheDocument();
    unmount();
    vi.unstubAllGlobals();

    await setup(summaryOf([{ description: "字".repeat(500), truncated: false }]));
    expect(screen.queryByText(/已截斷/)).not.toBeInTheDocument();
  });

  it("截斷標示是獨立元素，不混進敘述文字", async () => {
    await setup(summaryOf([{ description: "被截斷的敘述", truncated: true }]));
    const desc = within(region()).getByText("被截斷的敘述");
    expect(desc.textContent).toBe("被截斷的敘述");
    expect(desc).not.toContainElement(within(region()).getByText(/已截斷/));
  });
});
