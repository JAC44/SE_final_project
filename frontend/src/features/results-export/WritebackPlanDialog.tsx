import type { WritebackPlan } from "../../api/types";

/** 本機時間的 hh:mm。 */
export function formatClock(iso: string): string {
  const d = new Date(iso);
  return `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
}

interface Props {
  plan: WritebackPlan;
  busy: boolean;
  onCancel: () => void;
  onConfirm: () => void;
}

/** 寫回前的覆蓋確認：所有內容皆以純文字（React 文字節點）顯示。 */
export function WritebackPlanDialog({ plan, busy, onCancel, onConfirm }: Props) {
  const overwriting = plan.cells.filter((c) => c.currentText !== null && c.currentText !== "");
  return (
    <div role="dialog" aria-modal="true" aria-label="確認寫回">
      <h3>寫回 Guided Notes</h3>
      <p>
        將把勝出答案寫入「{plan.spreadsheetTitle}」：共 {plan.questionCount} 題、{plan.cellCount} 個儲存格
        {plan.overwriteCount > 0 ? `，其中 ${plan.overwriteCount} 格會覆蓋現有內容` : ""}。
      </p>
      {plan.lastWrittenAt && <p>已於 {formatClock(plan.lastWrittenAt)} 寫回過，再寫回會以本次結果覆蓋。</p>}
      {plan.readError && <p role="alert">{plan.readError.message}（無法顯示目前內容）</p>}

      <h4>將寫入的儲存格</h4>
      <ul aria-label="將寫入的儲存格">
        {plan.cells.map((c) => (
          <li key={`${c.questionNumber}-${c.cellIndex}`}>
            {`題號 ${c.questionNumber}（第 ${c.cellIndex} 格）${c.location}：`}
            <span>{c.answer}</span>
          </li>
        ))}
      </ul>

      {overwriting.length > 0 && (
        <>
          <h4>將覆蓋的儲存格與目前內容</h4>
          <ul aria-label="將覆蓋的儲存格">
            {overwriting.map((c) => (
              <li key={`${c.questionNumber}-${c.cellIndex}`}>
                {`${c.location} 目前內容：`}
                <span>{c.currentText}</span>
              </li>
            ))}
          </ul>
        </>
      )}

      {plan.skippedQuestions.length > 0 && (
        <p>{`無人答對、不寫入的題號：${plan.skippedQuestions.join("、")}`}</p>
      )}

      <button onClick={onCancel} disabled={busy}>
        取消
      </button>
      <button onClick={onConfirm} disabled={busy}>
        確認寫回
      </button>
    </div>
  );
}
