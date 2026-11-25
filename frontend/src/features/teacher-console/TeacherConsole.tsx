import { useSession } from "../../session/SessionProvider";
import { PhaseBadge } from "../../shared/components/PhaseBadge";
import { PublishedResults } from "../../shared/components/PublishedResults";
import { AnswerBoard } from "../answer-board/AnswerBoard";
import { ResultConfirmationPanel } from "../answer-board/ResultConfirmationPanel";
import { QuestionImportPanel } from "../question-import/QuestionImportPanel";
import { ResultsExportPanel } from "../results-export/ResultsExportPanel";
import { GroupPanel } from "./GroupPanel";
import { PhaseControls } from "./PhaseControls";

export function TeacherConsole() {
  const { phase, view } = useSession();
  return (
    <main>
      <h1>老師控制台</h1>
      <p>
        目前階段：<PhaseBadge phase={phase} />
      </p>
      <PhaseControls />
      <QuestionImportPanel />
      {/* 搶答中以後：作答狀況；已結束：結果確認；結果已公布：公布結果（皆由 view 決定是否顯示） */}
      <AnswerBoard />
      <ResultConfirmationPanel />
      {view?.role === "teacher" && view.phase === "RESULT_PUBLISHED" && phase === "RESULT_PUBLISHED" && (
        <PublishedResults results={view.results} />
      )}
      <ResultsExportPanel />
      <GroupPanel />
    </main>
  );
}
