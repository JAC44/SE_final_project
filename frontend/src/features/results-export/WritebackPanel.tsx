import { useState } from "react";
import { ApiError, getWritebackPlan, postWriteback } from "../../api/http";
import type { ExportBlock, WritebackPlan, WritebackResult } from "../../api/types";
import { useSession } from "../../session/SessionProvider";
import { ErrorMessage } from "../../shared/components/ErrorMessage";
import { WritebackPlanDialog } from "./WritebackPlanDialog";

/** view 沒有 export 區塊時視為預設值（未匯出、沒有寫回進行中、沒有上次結果）。 */
export const DEFAULT_EXPORT: ExportBlock = {
  csvExportedAt: null,
  writeback: { inProgress: false, last: null },
};

function newer(a: WritebackResult | null, b: WritebackResult | null): WritebackResult | null {
  if (!a) return b;
  if (!b) return a;
  return Date.parse(b.finishedAt) > Date.parse(a.finishedAt) ? b : a;
}

function ResultBlock({ result }: { result: WritebackResult }) {
  return (
    <section aria-label="寫回結果">
      {result.status === "SUCCEEDED" && (
        <p>{`已寫回 ${result.questionCount} 題、${result.cellCount} 個儲存格`}</p>
      )}

      {result.status === "FAILED" && (
        <>
          <p>{result.message ?? "寫回失敗，未寫入任何儲存格"}</p>
          {result.serviceAccountEmail && <p>{`服務帳戶：${result.serviceAccountEmail}`}</p>}
          {result.mismatches.length > 0 && (
            <ul aria-label="版面不符的題目">
              {result.mismatches.map((m) => (
                <li key={`${m.questionNumber}-${m.reason}`}>{`題號 ${m.questionNumber}：${m.reason}`}</li>
              ))}
            </ul>
          )}
        </>
      )}

      {result.status === "INTERRUPTED" && (
        <>
          <p>{result.message ?? "寫入過程中斷，無法確認全部完成"}</p>
          <p>已確認寫入的儲存格：</p>
          <ul aria-label="已確認寫入">
            {result.writtenCells.length === 0 ? (
              <li>（無）</li>
            ) : (
              result.writtenCells.map((cell) => <li key={cell}>{cell}</li>)
            )}
          </ul>
          <p>未確認的儲存格：</p>
          <ul aria-label="未確認">
            {result.unwrittenCells.length === 0 ? (
              <li>（無）</li>
            ) : (
              result.unwrittenCells.map((cell) => <li key={cell}>{cell}</li>)
            )}
          </ul>
          <p>請再按一次寫回，以補齊未確認的儲存格。</p>
        </>
      )}
    </section>
  );
}

export function WritebackPanel() {
  const { phase, token, view } = useSession();
  const exportBlock =
    (view?.role === "teacher" && view.phase === "RESULT_PUBLISHED" ? view.export : undefined) ??
    DEFAULT_EXPORT;

  const [plan, setPlan] = useState<WritebackPlan | null>(null);
  const [loadingPlan, setLoadingPlan] = useState(false);
  const [writing, setWriting] = useState(false);
  const [localResult, setLocalResult] = useState<WritebackResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  const inProgress = exportBlock.writeback.inProgress || writing;
  const result = newer(exportBlock.writeback.last, localResult);

  async function openPlan() {
    setError(null);
    setLoadingPlan(true);
    try {
      setPlan(await getWritebackPlan(token));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "發生未預期的錯誤，請稍後再試");
    } finally {
      setLoadingPlan(false);
    }
  }

  async function confirm() {
    setError(null);
    setWriting(true);
    try {
      setLocalResult(await postWriteback(token));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "發生未預期的錯誤，請稍後再試");
    } finally {
      setWriting(false);
      setPlan(null);
    }
  }

  return (
    <>
      <button
        disabled={phase !== "RESULT_PUBLISHED" || inProgress || loadingPlan}
        onClick={openPlan}
      >
        寫回 Guided Notes
      </button>
      {inProgress && <span>寫回中</span>}
      {plan && (
        <WritebackPlanDialog plan={plan} busy={writing} onCancel={() => setPlan(null)} onConfirm={confirm} />
      )}
      <ErrorMessage message={error} />
      {result && <ResultBlock result={result} />}
    </>
  );
}
