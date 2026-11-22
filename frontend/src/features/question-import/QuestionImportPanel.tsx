import { useEffect, useState, type FormEvent } from "react";
import { ApiError, apiFetch } from "../../api/http";
import type { ImportStatus, ImportSummary, LayoutSummary } from "../../api/types";
import { useSession } from "../../session/SessionProvider";
import { ErrorMessage } from "../../shared/components/ErrorMessage";

interface ImportFailure {
  message: string;
  details: string[];
  email: string | null;
}

const DETECTED_BY_LABELS: Record<LayoutSummary["detectedBy"], string> = {
  HEADER: "依表頭文字",
  FALLBACK: "備援規則（沒有找到表頭）",
};

function toFailure(err: unknown): ImportFailure {
  if (err instanceof ApiError) {
    const details = Array.isArray(err.extra.details)
      ? (err.extra.details as unknown[]).map(String)
      : [];
    const email = typeof err.extra.serviceAccountEmail === "string" ? err.extra.serviceAccountEmail : null;
    return { message: err.message, details, email };
  }
  return { message: "發生未預期的錯誤，請稍後再試", details: [], email: null };
}

function describeLayout(layout: LayoutSummary): string {
  const header = layout.headerRow === null ? "無表頭列" : `表頭列 ${layout.headerRow}`;
  return `${layout.sheetName}：${header}、題號欄 ${layout.numberColumn}、作答欄 ${layout.answerColumn}、辨識方式：${DETECTED_BY_LABELS[layout.detectedBy]}`;
}

export function QuestionImportPanel() {
  const { token, questions, setQuestions } = useSession();
  const [source, setSource] = useState("");
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<ImportFailure | null>(null);

  // 進入畫面時取得目前題庫；之後由 questions_updated 推送更新
  useEffect(() => {
    if (!token) return;
    let cancelled = false;
    apiFetch<ImportStatus>("/api/questions/import-status", { token })
      .then((status) => {
        if (!cancelled) setQuestions(status.current);
      })
      .catch(() => {
        /* 取不到目前題庫不影響匯入；錯誤在匯入時顯示 */
      });
    return () => {
      cancelled = true;
    };
  }, [token, setQuestions]);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (busy) return;
    setBusy(true);
    setFailure(null);
    try {
      const summary = await apiFetch<ImportSummary>("/api/questions/import", {
        method: "POST",
        body: { source },
        token,
      });
      setQuestions(summary);
    } catch (err) {
      setFailure(toFailure(err)); // 失敗時保留原本的摘要（題庫沒有改變）
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-label="題目匯入">
      <h2>匯入題目</h2>
      <form onSubmit={submit}>
        <label>
          試算表連結或 ID
          <input
            aria-label="試算表連結或 ID"
            value={source}
            onChange={(e) => setSource(e.target.value)}
            disabled={busy}
          />
        </label>
        <button type="submit" disabled={busy}>
          {busy ? "匯入中…" : "匯入"}
        </button>
      </form>

      {failure && (
        <div>
          <ErrorMessage message={failure.message} />
          {failure.details.length > 0 && (
            <ul aria-label="錯誤細節">
              {failure.details.map((d) => (
                <li key={d}>{d}</li>
              ))}
            </ul>
          )}
          {failure.email && (
            <p>
              服務帳戶：<code>{failure.email}</code>
            </p>
          )}
        </div>
      )}

      {questions && <ImportedSummary summary={questions} />}
    </section>
  );
}

function ImportedSummary({ summary }: { summary: ImportSummary }) {
  return (
    <div aria-label="目前題庫">
      <h3>{summary.title}</h3>
      <p>
        共 {summary.questionCount} 題、{summary.answerCellCount} 個作答格
      </p>
      <ul aria-label="題號清單">
        {summary.questions.map((q) => (
          <li key={q.number}>
            題號 {q.number}：{q.answerCells.length} 個作答格
          </li>
        ))}
      </ul>
      <details>
        <summary>辨識細節</summary>
        <ul aria-label="作答格位置">
          {summary.questions.map((q) => (
            <li key={q.number}>
              {q.number}：{q.answerCells.join("、")}
            </li>
          ))}
        </ul>
        <ul aria-label="工作表版面">
          {summary.layouts.map((layout) => (
            <li key={layout.sheetName}>{describeLayout(layout)}</li>
          ))}
        </ul>
      </details>
    </div>
  );
}
