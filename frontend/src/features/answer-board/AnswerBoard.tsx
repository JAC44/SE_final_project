import { useSession } from "../../session/SessionProvider";
import { QuestionCellDescription } from "../../shared/components/QuestionCellDescription";

/** 老師的作答狀況：每題 × 每組。資料全部來自伺服器投影的 view（board、groups），畫面不推算順位。 */
export function AnswerBoard() {
  const { view } = useSession();
  if (!view || view.role !== "teacher" || view.phase === "PREPARING") return null;
  const { groups, board } = view;
  return (
    <section aria-label="作答狀況">
      <h2>作答狀況</h2>
      {board.map((entry) => {
        const n = entry.question.number;
        const unsubmitted = groups.filter((g) => !entry.submissions.some((s) => s.group === g));
        return (
          <div key={n} data-testid={`board-${n}`}>
            <h3>{`題號 ${n}`}</h3>
            {entry.question.cells.map((cell) => (
              <div key={cell.index}>
                <p>{`第 ${cell.index} 格`}</p>
                <QuestionCellDescription
                  description={cell.description}
                  truncated={cell.descriptionTruncated}
                />
              </div>
            ))}
            {entry.submissions.map((s) => (
              <div key={s.group} data-testid={`board-row-${n}-${s.group}`}>
                <p>{`順位 ${s.rank}　${s.group}`}</p>
                {s.answers.map((answer, i) => (
                  <p
                    key={i}
                    data-testid={`board-answer-${n}-${s.group}-${i + 1}`}
                    style={{ whiteSpace: "pre-wrap" }}
                  >
                    {answer}
                  </p>
                ))}
              </div>
            ))}
            {unsubmitted.map((g) => (
              <div key={g} data-testid={`board-row-${n}-${g}`}>
                <p>{`${g}：未送出`}</p>
              </div>
            ))}
          </div>
        );
      })}
    </section>
  );
}
