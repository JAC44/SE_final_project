import { useEffect, useRef, useState, type FormEvent } from "react";
import { ApiError, apiFetch } from "../../api/http";
import type {
  ImportStatus,
  ImportSummary,
  LayoutSummary,
  ServiceAccountInfo,
} from "../../api/types";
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
  const description = layout.descriptionColumn ? `敘述欄 ${layout.descriptionColumn}` : "未找到敘述欄";
  return `${layout.sheetName}：${header}、題號欄 ${layout.numberColumn}、作答欄 ${layout.answerColumn}、辨識方式：${DETECTED_BY_LABELS[layout.detectedBy]}、${description}`;
}

export const NO_DESCRIPTION = "（無題目敘述）";
export const TRUNCATED_NOTICE = "…（已截斷，只顯示前 500 字）";

/** 每題一個預設展開的 details；敘述一律是 React 文字節點（不渲染任何標籤、Markdown 或網址）。 */
function QuestionDescriptions({ summary }: { summary: ImportSummary }) {
  return (
    <div aria-label="題目敘述">
      <h4>題目敘述</h4>
      {summary.questions.map((q) => (
        <details key={q.number} open>
          <summary>{`題號 ${q.number} 的敘述`}</summary>
          {q.answerCells.map((cell, i) => {
            const detail = q.answerCellDetails?.find((d) => d.cell === cell);
            return (
              <div key={cell}>
                <p>{`第 ${i + 1} 格（${cell}）`}</p>
                {detail?.description ? (
                  <p className="question-description" style={{ whiteSpace: "pre-wrap" }}>
                    {detail.description}
                  </p>
                ) : (
                  <p>{NO_DESCRIPTION}</p>
                )}
                {detail?.descriptionTruncated && <p>{TRUNCATED_NOTICE}</p>}
              </div>
            );
          })}
        </details>
      ))}
    </div>
  );
}

export const LOCKED_REASON = "只有在「準備中」才能匯入題目";
const COPIED = "已複製";
const COPY_FAILED = "無法自動複製，已選取 email，請按 Ctrl+C 複製";

export function QuestionImportPanel() {
  const { token, phase, questions, setQuestions } = useSession();
  const [source, setSource] = useState("");
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<ImportFailure | null>(null);
  const [account, setAccount] = useState<ServiceAccountInfo | null>(null);
  const [copyMessage, setCopyMessage] = useState<string | null>(null);
  const emailRef = useRef<HTMLElement | null>(null);

  const locked = phase !== null && phase !== "PREPARING";
  const unconfigured = account !== null && !account.configured;

  // 進入畫面時取得服務帳戶資訊與目前題庫；之後由 questions_updated 推送更新
  useEffect(() => {
    if (!token) return;
    let cancelled = false;
    apiFetch<ImportStatus>("/api/questions/import-status", { token })
      .then((status) => {
        if (cancelled) return;
        setAccount(status.serviceAccount);
        setQuestions(status.current);
      })
      .catch(() => {
        /* 取不到目前題庫不影響匯入；錯誤在匯入時顯示 */
      });
    return () => {
      cancelled = true;
    };
  }, [token, setQuestions]);

  function selectEmail() {
    const el = emailRef.current;
    const selection = window.getSelection();
    if (!el || !selection) return;
    const range = document.createRange();
    range.selectNodeContents(el);
    selection.removeAllRanges();
    selection.addRange(range);
  }

  async function copyEmail() {
    if (!account?.email) return;
    try {
      await navigator.clipboard.writeText(account.email);
      setCopyMessage(COPIED);
    } catch {
      // 沒有剪貼簿權限或 API：選取文字讓老師手動複製
      selectEmail();
      setCopyMessage(COPY_FAILED);
    }
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (busy || locked || unconfigured) return;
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
      {account?.configured && account.email && (
        <div aria-label="服務帳戶">
          <p>
            服務帳戶 email：<code ref={emailRef}>{account.email}</code>{" "}
            <button type="button" onClick={copyEmail}>
              複製
            </button>{" "}
            {copyMessage && <span role="status">{copyMessage}</span>}
          </p>
          <p>{account.setupHint}</p>
        </div>
      )}
      {unconfigured && <p aria-label="服務帳戶未設定">{account.setupHint}</p>}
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
        <button type="submit" disabled={busy || locked || unconfigured}>
          {busy ? "匯入中…" : "匯入"}
        </button>
        {locked && <p>{LOCKED_REASON}</p>}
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
      <QuestionDescriptions summary={summary} />
    </div>
  );
}
