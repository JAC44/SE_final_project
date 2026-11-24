import type { Phase } from "../../api/types";
import { useSession } from "../../session/SessionProvider";
import { PhaseBadge } from "../../shared/components/PhaseBadge";
import { PublishedResults } from "../../shared/components/PublishedResults";
import { AnsweringView } from "./AnsweringView";
import { AwaitingConfirmation } from "./AwaitingConfirmation";

const PHASE_HINTS: Record<Phase, string> = {
  PREPARING: "等待老師開啟搶答",
  ANSWERING: "搶答進行中",
  ENDED: "搶答已結束，等待老師公布結果",
  RESULT_PUBLISHED: "結果已公布",
};

export function StudentActivityPage() {
  const { group, phase, view } = useSession();
  // view 可能還是 null（尚未收到 snapshot.view），或比 phase 慢一步（phase_changed 先到）：
  // 只有階段相符時才使用 view，其餘時候只顯示階段
  const current = view && view.role === "student" && view.phase === phase ? view : null;
  return (
    <main>
      <h1>
        組別：<span data-testid="student-group">{group}</span>
      </h1>
      <p>
        目前階段：<PhaseBadge phase={phase} />
      </p>
      {phase && <p>{PHASE_HINTS[phase]}</p>}
      {phase === "ANSWERING" && <AnsweringView />}
      {phase === "ENDED" && <AwaitingConfirmation />}
      {current?.phase === "RESULT_PUBLISHED" && <PublishedResults results={current.results} />}
    </main>
  );
}
