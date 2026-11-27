import { vi } from "vitest";
import type { ExportBlock, TeacherView, WritebackPlan, WritebackResult } from "../api/types";

/** 老師「結果已公布」的 view；export 省略時代表伺服器沒有任何匯出或寫回紀錄。 */
export function publishedTeacherView(exportBlock?: ExportBlock): TeacherView {
  const view: TeacherView = {
    role: "teacher",
    phase: "RESULT_PUBLISHED",
    groups: ["Group1", "Group2"],
    board: [],
    results: [],
  };
  if (exportBlock) (view as { export?: ExportBlock }).export = exportBlock;
  return view;
}

export function samplePlan(overrides: Partial<WritebackPlan> = {}): WritebackPlan {
  return {
    spreadsheetTitle: "計算機概論基礎 學習單",
    questionCount: 2,
    cellCount: 3,
    overwriteCount: 1,
    lastWrittenAt: null,
    cells: [
      { questionNumber: "1", cellIndex: 1, location: "學習單!G5", answer: "CPU", currentText: "（1）" },
      { questionNumber: "1", cellIndex: 2, location: "學習單!G6", answer: "作業系統", currentText: null },
      { questionNumber: "2", cellIndex: 1, location: "學習單!G8", answer: "<b>粗體</b>", currentText: null },
    ],
    skippedQuestions: ["4"],
    readError: null,
    ...overrides,
  };
}

export function sampleResult(overrides: Partial<WritebackResult> = {}): WritebackResult {
  return {
    finishedAt: "2026-11-25T06:31:12Z",
    status: "SUCCEEDED",
    questionCount: 2,
    cellCount: 3,
    writtenCells: ["學習單!G5", "學習單!G6", "學習單!G8"],
    unwrittenCells: [],
    errorCode: null,
    message: "已寫回 2 題、3 個儲存格",
    serviceAccountEmail: null,
    mismatches: [],
    ...overrides,
  };
}

export function jsonResponse(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

type Route = (init: RequestInit) => Response | Promise<Response>;

/** 依「方法 + 路徑」回應的假 fetch；沒有對應路由時直接失敗，避免測試悄悄打到別的端點。 */
export function routeFetch(routes: Record<string, Route>) {
  const fn = vi.fn(async (url: string, init: RequestInit = {}) => {
    const key = `${init.method ?? "GET"} ${url}`;
    const route = routes[key];
    if (!route) throw new Error(`未預期的請求：${key}`);
    return route(init);
  });
  vi.stubGlobal("fetch", fn);
  return fn;
}

export function callsTo(fn: ReturnType<typeof vi.fn>, method: string, url: string) {
  return fn.mock.calls.filter(
    ([u, init]) => u === url && ((init as RequestInit | undefined)?.method ?? "GET") === method,
  );
}
