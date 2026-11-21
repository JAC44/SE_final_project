import { useSession } from "../../session/SessionProvider";
import { PhaseBadge } from "../../shared/components/PhaseBadge";
import { PhaseControls } from "./PhaseControls";

export function TeacherConsole() {
  const { phase } = useSession();
  return (
    <main>
      <h1>老師控制台</h1>
      <p>
        目前階段：<PhaseBadge phase={phase} />
      </p>
      <PhaseControls />
      {/* 組別面板（US4）放在這裡 */}
      <section data-testid="group-panel-slot" />
    </main>
  );
}
