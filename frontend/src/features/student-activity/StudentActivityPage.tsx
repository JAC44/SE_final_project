import type { Phase } from "../../api/types";
import { useSession } from "../../session/SessionProvider";
import { PhaseBadge } from "../../shared/components/PhaseBadge";

const PHASE_HINTS: Record<Phase, string> = {
  PREPARING: "等待老師開啟搶答",
  ANSWERING: "搶答進行中",
  ENDED: "搶答已結束，等待老師公布結果",
  RESULT_PUBLISHED: "結果已公布",
};

export function StudentActivityPage() {
  const { group, phase } = useSession();
  return (
    <main>
      <h1>
        組別：<span data-testid="student-group">{group}</span>
      </h1>
      <p>
        目前階段：<PhaseBadge phase={phase} />
      </p>
      {phase && <p>{PHASE_HINTS[phase]}</p>}
      {/* 子功能 3（作答）與子功能 4（結果）在此擴充 */}
    </main>
  );
}
