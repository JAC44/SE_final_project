import type { ResultView } from "../../api/types";
import { QuestionCellDescription } from "./QuestionCellDescription";

/**
 * 公布結果（學生與老師共用）。勝出組、各組答案與順位全部直接取自伺服器的 results，
 * 畫面不自己推算；答案與敘述一律是純文字節點。
 */
export function PublishedResults({ results }: { results: ResultView[] }) {
  return (
    <section aria-label="公布結果">
      {results.map((r) => {
        const n = r.question.number;
        return (
          <div key={n} data-testid={`result-${n}`}>
            <h3>{`題號 ${n}`}</h3>
            {r.question.cells.map((cell) => (
              <div key={cell.index}>
                <p>{`第 ${cell.index} 格`}</p>
                <QuestionCellDescription
                  description={cell.description}
                  truncated={cell.descriptionTruncated}
                />
              </div>
            ))}
            <p data-testid={`decision-${n}`}>
              {r.decision.kind === "WINNER" ? `勝出組：${r.decision.winnerGroup}` : "無人答對"}
            </p>
            {r.submissions.length === 0 ? (
              <p>沒有組別送出答案</p>
            ) : (
              r.submissions.map((s) => (
                <div key={s.group} data-testid={`result-row-${n}-${s.group}`}>
                  <p>{`順位 ${s.rank}　${s.group}`}</p>
                  {s.answers.map((answer, i) => (
                    <p
                      key={i}
                      data-testid={`result-answer-${n}-${s.group}-${i + 1}`}
                      style={{ whiteSpace: "pre-wrap" }}
                    >
                      {answer}
                    </p>
                  ))}
                </div>
              ))
            )}
          </div>
        );
      })}
    </section>
  );
}
