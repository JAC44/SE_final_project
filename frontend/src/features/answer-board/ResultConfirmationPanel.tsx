import { useState } from "react";
import { ApiError, apiFetch } from "../../api/http";
import type { DecisionView } from "../../api/types";
import { useSession } from "../../session/SessionProvider";
import { ErrorMessage } from "../../shared/components/ErrorMessage";

const NO_CORRECT = "NO_CORRECT";
const NO_CORRECT_LABEL = "無人答對";

type Pending =
  | { kind: "decision"; number: string; from: string; to: string; value: string }
  | { kind: "publish" };

function decisionLabel(d: DecisionView): string {
  const base = d.kind === "WINNER" ? (d.winnerGroup ?? "") : NO_CORRECT_LABEL;
  return d.isDefault ? `${base}（預設）` : base;
}

function selectValue(d: DecisionView): string {
  return d.kind === "WINNER" ? (d.winnerGroup ?? NO_CORRECT) : NO_CORRECT;
}

/**
 * 已結束：老師確認每題勝出組並公布。改選、標記無人答對與公布前都先顯示確認提示（role="dialog"），
 * 取消不送請求。判定的內容來自伺服器的 view.decisions，畫面不自己推算預設值。
 */
export function ResultConfirmationPanel() {
  const { view, token } = useSession();
  const [pending, setPending] = useState<Pending | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (!view || view.role !== "teacher" || view.phase !== "ENDED") return null;
  const { board, decisions } = view;

  function choose(d: DecisionView, value: string) {
    if (value === selectValue(d)) return; // 與目前相同：不產生變更、不提示
    setError(null);
    setPending({
      kind: "decision",
      number: d.questionNumber,
      from: decisionLabel(d),
      to: value === NO_CORRECT ? NO_CORRECT_LABEL : value,
      value,
    });
  }

  async function confirm() {
    const action = pending;
    setPending(null);
    if (!action) return;
    setBusy(true);
    setError(null);
    try {
      if (action.kind === "decision") {
        const body =
          action.value === NO_CORRECT
            ? { questionNumber: action.number, kind: NO_CORRECT }
            : { questionNumber: action.number, kind: "WINNER", winnerGroup: action.value };
        await apiFetch("/api/results/decisions", { method: "POST", token, body });
      } else {
        await apiFetch("/api/activity/phase/publish-result", { method: "POST", token });
      }
      // 成功後畫面由 WebSocket 的 view_updated 更新
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "發生未預期的錯誤，請稍後再試");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-label="結果確認">
      <h2>結果確認</h2>
      {decisions.map((d) => {
        const n = d.questionNumber;
        const submitted = board.find((b) => b.question.number === n)?.submissions ?? [];
        return (
          <div key={n} data-testid={`decision-${n}`}>
            <h3>{`題號 ${n}`}</h3>
            <p data-testid={`current-${n}`}>{decisionLabel(d)}</p>
            <select
              aria-label={`題 ${n} 判定`}
              value={selectValue(d)}
              disabled={busy}
              onChange={(e) => choose(d, e.target.value)}
            >
              {submitted.map((s) => (
                <option key={s.group} value={s.group}>
                  {s.group}
                </option>
              ))}
              <option value={NO_CORRECT}>{NO_CORRECT_LABEL}</option>
            </select>
          </div>
        );
      })}
      <button disabled={busy} onClick={() => setPending({ kind: "publish" })}>
        公布結果
      </button>
      <ErrorMessage message={error} />
      {pending?.kind === "decision" && (
        <div role="dialog" aria-label="確認改選判定">
          <p>{`題 ${pending.number}：原判定 ${pending.from} → 新判定 ${pending.to}`}</p>
          <button onClick={confirm}>確認</button>
          <button onClick={() => setPending(null)}>取消</button>
        </div>
      )}
      {pending?.kind === "publish" && (
        <div role="dialog" aria-label="確認公布結果">
          <p>公布後不可再改選判定，確定要公布結果嗎？</p>
          <button onClick={confirm}>確認</button>
          <button onClick={() => setPending(null)}>取消</button>
        </div>
      )}
    </section>
  );
}
