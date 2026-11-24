import type { ApiErrorBody, View } from "./types";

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
