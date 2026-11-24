import { useState } from "react";
import { ApiError, submitAnswers } from "../../api/http";
import type { OwnSubmissionView, QuestionView } from "../../api/types";
import { useSession } from "../../session/SessionProvider";
import { QuestionCellDescription } from "../../shared/components/QuestionCellDescription";
import { graphemeLength } from "../../shared/text/graphemeLength";

const MAX_ANSWER_LENGTH = 200;

/** 與伺服器相同的正規化：換行統一後去除前後空白（含全形空白）。只用於提示，送出時仍送原文。 */
function normalized(text: string): string {
  return text.replace(/\r\n?/g, "\n").trim();
}

function numberList(cells: number[]): string {
  return cells.join("、");
}

function toNumbers(value: unknown): number[] {
  return Array.isArray(value) ? value.filter((n): n is number => typeof n === "number") : [];
}

/** 本組已送出的答案：純文字、不可編輯。 */
function SubmittedAnswers({ question, own }: { question: QuestionView; own: OwnSubmissionView }) {
  return (
    <div>
      <p>本組已送出</p>
      {own.answers.map((answer, i) => (
        <div key={i}>
          <p>{`第 ${i + 1} 格的答案`}</p>
          <p
            data-testid={`own-answer-${question.number}-${i + 1}`}
            style={{ whiteSpace: "pre-wrap" }}
          >
            {answer}
          </p>
        </div>
      ))}
    </div>
  );
}

function QuestionForm({ question, own }: { question: QuestionView; own: OwnSubmissionView | undefined }) {
  const { token, setView } = useSession();
  // 草稿只存在元件狀態（React state）：不寫入 Cookie 或任何瀏覽器儲存
  const [drafts, setDrafts] = useState<string[]>(() => question.cells.map(() => ""));
  const [invalid, setInvalid] = useState<number[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const counts = drafts.map((d) => graphemeLength(normalized(d)));
  const anyOver = counts.some((c) => c > MAX_ANSWER_LENGTH);

  function edit(index: number, value: string) {
    setDrafts((prev) => prev.map((d, i) => (i === index ? value : d)));
  }

  async function submit() {
    const empty = drafts.flatMap((d, i) => (normalized(d) === "" ? [i + 1] : []));
    if (empty.length > 0) {
      setInvalid(empty);
      setError(`第 ${numberList(empty)} 格尚未填寫`);
      return; // 有空白格就不送出：整題一次送出，不做部分送出
    }
    setBusy(true);
    setError(null);
    setInvalid([]);
    try {
      const res = await submitAnswers(token, question.number, drafts);
      setView(res.view);
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
        setInvalid([...toNumbers(err.extra.emptyCells), ...toNumbers(err.extra.tooLongCells)]);
      } else {
        setError("發生未預期的錯誤，請稍後再試");
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <div data-testid={`question-${question.number}`}>
      <h3>{`題號 ${question.number}`}</h3>
      {own ? (
        <>
          {question.cells.map((cell) => (
            <div key={cell.index}>
              <p>{`第 ${cell.index} 格`}</p>
              <QuestionCellDescription
                description={cell.description}
                truncated={cell.descriptionTruncated}
              />
            </div>
          ))}
          <SubmittedAnswers question={question} own={own} />
        </>
      ) : (
        <>
          {question.cells.map((cell, i) => (
            <div key={cell.index}>
              <p>{`第 ${cell.index} 格`}</p>
              <QuestionCellDescription
                description={cell.description}
                truncated={cell.descriptionTruncated}
              />
              <textarea
                aria-label={`題 ${question.number} 第 ${cell.index} 格`}
                aria-invalid={invalid.includes(cell.index)}
                value={drafts[i]}
                onChange={(e) => edit(i, e.target.value)}
                rows={3}
              />
              <span data-testid={`count-${question.number}-${cell.index}`}>
                {`${counts[i]}／${MAX_ANSWER_LENGTH}`}
              </span>
              {counts[i] > MAX_ANSWER_LENGTH && <span>{` 超過 ${MAX_ANSWER_LENGTH} 字`}</span>}
            </div>
          ))}
          {error && <p role="alert">{error}</p>}
          <button disabled={busy || anyOver} onClick={submit}>
            {`送出題 ${question.number}`}
          </button>
        </>
      )}
    </div>
  );
}

/** 搶答中的作答畫面：依伺服器投影的 view 列出題目；每題整題一次送出。 */
export function AnsweringView() {
  const { view } = useSession();
  if (!view || view.role !== "student" || view.phase !== "ANSWERING") return null;
  return (
    <section aria-label="題目與作答">
      {view.questions.map((q) => (
        <QuestionForm
          key={q.number}
          question={q}
          own={view.ownSubmissions.find((s) => s.questionNumber === q.number)}
        />
      ))}
    </section>
  );
}
