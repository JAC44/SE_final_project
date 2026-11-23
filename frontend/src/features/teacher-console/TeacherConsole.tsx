import { useSession } from "../../session/SessionProvider";
import { PhaseBadge } from "../../shared/components/PhaseBadge";
import { QuestionImportPanel } from "../question-import/QuestionImportPanel";
import { GroupPanel } from "./GroupPanel";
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
      <QuestionImportPanel />
      <GroupPanel />
    </main>
  );
}
