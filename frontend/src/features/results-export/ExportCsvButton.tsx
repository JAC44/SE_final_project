import { useState } from "react";
import { ApiError, downloadCsv } from "../../api/http";
import { useSession } from "../../session/SessionProvider";
import { ErrorMessage } from "../../shared/components/ErrorMessage";
import { parseDownloadFilename } from "./downloadFilename";

/** 以 fetch（Authorization 標頭）取得 CSV → Blob → 暫時的 <a download> 觸發下載；token 不進網址。 */
export function ExportCsvButton() {
  const { phase, token } = useSession();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function exportCsv() {
    setError(null);
    setBusy(true);
    try {
      const { blob, contentDisposition } = await downloadCsv(token);
      const href = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = href;
      link.download = parseDownloadFilename(contentDisposition);
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(href);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "發生未預期的錯誤，請稍後再試");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <button disabled={busy || phase !== "RESULT_PUBLISHED"} onClick={exportCsv}>
        匯出 CSV
      </button>
      <ErrorMessage message={error} />
    </>
  );
}
