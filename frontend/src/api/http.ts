import type { ApiErrorBody, View, WritebackPlan, WritebackResult } from "./types";

export class ApiError extends Error {
  code: string;
  extra: Record<string, unknown>;
  constructor(code: string, message: string, extra: Record<string, unknown> = {}) {
    super(message);
    this.code = code;
    this.extra = extra;
  }
}

interface Options {
  method?: string;
  body?: unknown;
  token?: string | null;
}

/** 以 Authorization: Bearer 帶 token；不使用 Cookie（credentials: "omit"）。 */
export async function apiFetch<T>(path: string, opts: Options = {}): Promise<T> {
  const headers: Record<string, string> = {};
  if (opts.body !== undefined) headers["Content-Type"] = "application/json";
  if (opts.token) headers["Authorization"] = `Bearer ${opts.token}`;

  const res = await fetch(path, {
    method: opts.method ?? "GET",
    headers,
    body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
    credentials: "omit",
  });

  if (!res.ok) {
    let parsed: ApiErrorBody | null = null;
    try {
      parsed = (await res.json()) as ApiErrorBody;
    } catch {
      /* 非 JSON 回應 */
    }
    if (parsed?.error) {
      const { code, message, ...extra } = parsed.error;
      throw new ApiError(code, message, extra);
    }
    throw new ApiError("UNKNOWN", "發生未預期的錯誤，請稍後再試");
  }
  return (await res.json()) as T;
}

async function throwApiError(res: Response): Promise<never> {
  let parsed: ApiErrorBody | null = null;
  try {
    parsed = (await res.json()) as ApiErrorBody;
  } catch {
    /* 非 JSON 回應 */
  }
  if (parsed?.error) {
    const { code, message, ...extra } = parsed.error;
    throw new ApiError(code, message, extra);
  }
  throw new ApiError("UNKNOWN", "發生未預期的錯誤，請稍後再試");
}

export interface CsvDownload {
  blob: Blob;
  contentDisposition: string | null;
}

/**
 * 以 fetch ＋ Authorization 標頭取得 CSV（token 只在標頭，不會出現在網址）；
 * 呼叫端再以 Blob 與暫時的 <a download> 觸發下載。
 */
export async function downloadCsv(token: string | null): Promise<CsvDownload> {
  const headers: Record<string, string> = {};
  if (token) headers["Authorization"] = `Bearer ${token}`;
  const res = await fetch("/api/results/export.csv", { method: "GET", headers, credentials: "omit" });
  if (!res.ok) return throwApiError(res);
  return { blob: await res.blob(), contentDisposition: res.headers.get("Content-Disposition") };
}

export function getWritebackPlan(token: string | null): Promise<WritebackPlan> {
  return apiFetch<WritebackPlan>("/api/writeback/plan", { token });
}

export function postWriteback(token: string | null): Promise<WritebackResult> {
  return apiFetch<WritebackResult>("/api/writeback", { method: "POST", token });
}

export function postRestart(token: string | null): Promise<{ accepted: boolean; phase: string }> {
  return apiFetch("/api/activity/phase/restart", { method: "POST", token });
}

export interface SubmitAnswersResponse {
  accepted: boolean;
  /** 送出者的新 view（學生投影，不含順位） */
  view: View;
}

/** 整題一次送出：本體只有題號與依格序排列的所有答案（伺服器全部接受或全部拒絕）。 */
export function submitAnswers(
  token: string | null,
  questionNumber: string,
  answers: string[],
): Promise<SubmitAnswersResponse> {
  return apiFetch<SubmitAnswersResponse>("/api/answers", {
    method: "POST",
    token,
    body: { questionNumber, answers },
  });
}
