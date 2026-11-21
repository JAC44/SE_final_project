import { useState } from "react";
import { ApiError, apiFetch } from "../../api/http";
import { useSession } from "../../session/SessionProvider";
import { ErrorMessage } from "../../shared/components/ErrorMessage";

export function PhaseControls() {
  const { phase, token } = useSession();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function act(path: "open-answering" | "end-answering") {
    setError(null);
    setBusy(true);
    try {
      // 成功後畫面由 WebSocket 的 phase_changed 更新
      await apiFetch(`/api/activity/phase/${path}`, { method: "POST", token });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "發生未預期的錯誤，請稍後再試");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-label="階段控制">
      <button disabled={busy || phase !== "PREPARING"} onClick={() => act("open-answering")}>
        開啟搶答
      </button>
      <button disabled={busy || phase !== "ANSWERING"} onClick={() => act("end-answering")}>
        結束搶答
      </button>
      <ErrorMessage message={error} />
    </section>
  );
}
