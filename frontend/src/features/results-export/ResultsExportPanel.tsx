import { useSession } from "../../session/SessionProvider";
import { ExportCsvButton } from "./ExportCsvButton";
import { RestartButton } from "./RestartButton";
import { formatClock } from "./WritebackPlanDialog";
import { WritebackPanel } from "./WritebackPanel";

/** 老師的「匯出、寫回與重新開始」區塊：只在「已結束」與「結果已公布」顯示（學生端永遠沒有）。 */
export function ResultsExportPanel() {
  const { phase, view } = useSession();
  if (phase !== "ENDED" && phase !== "RESULT_PUBLISHED") return null;

  // export 區塊可能不存在（尚無紀錄），視為預設值
  const csvExportedAt =
    view?.role === "teacher" && view.phase === "RESULT_PUBLISHED" ? (view.export?.csvExportedAt ?? null) : null;

  return (
    <section aria-label="匯出、寫回與重新開始">
      <h2>匯出與重新開始</h2>
      <ExportCsvButton />
      {csvExportedAt && <span>{`已於 ${formatClock(csvExportedAt)} 匯出`}</span>}
      <WritebackPanel />
      <RestartButton />
    </section>
  );
}
