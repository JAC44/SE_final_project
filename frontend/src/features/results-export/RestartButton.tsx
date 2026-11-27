import { useState } from "react";
import { ApiError, postRestart } from "../../api/http";
import { useSession } from "../../session/SessionProvider";
import { ErrorMessage } from "../../shared/components/ErrorMessage";

/** 重新開始：只在「已結束」「結果已公布」可用；一定先經過確認提示，取消不送請求。 */
export function RestartButton() {
  const { phase, token } = useSession();
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const available = phase === "ENDED" || phase === "RESULT_PUBLISHED";

  async function restart() {
    setError(null);
    setBusy(true);
    try {
      // 成功後畫面由 WebSocket 的 phase_changed、questions_updated、view_updated 更新
      await postRestart(token);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "發生未預期的錯誤，請稍後再試");
    } finally {
      setBusy(false);
      setConfirming(false);
    }
  }

  return (
    <>
      <button disabled={busy || !available} onClick={() => setConfirming(true)}>
        重新開始
      </button>
      {confirming && (
        <div role="dialog" aria-modal="true" aria-label="確認重新開始">
          <p>
            重新開始會清除本場的題目與匯入來源、所有組別的作答與順位、判定結果，以及匯出與寫回紀錄，並回到「準備中」。
            組別與老師、學生的登入身分會保留。此操作無法復原。
          </p>
          <button onClick={() => setConfirming(false)}>取消</button>
          <button onClick={restart} disabled={busy}>
            確認重新開始
          </button>
        </div>
      )}
      <ErrorMessage message={error} />
    </>
  );
}
