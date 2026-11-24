export const NO_DESCRIPTION = "（無題目敘述）";
export const TRUNCATED_NOTICE = "…（已截斷，只顯示前 500 字）";

/**
 * 一個作答格的題目敘述（老師匯入畫面、學生作答畫面、老師作答狀況、公布結果共用）。
 * 敘述一律是 React 文字節點：不渲染任何標籤、Markdown 或網址；換行以 white-space: pre-wrap 保留。
 * 輸出的 DOM 與子功能 2 補充（003）相同，只回傳敘述段落（與可能的截斷標示），不含「第 n 格」標籤。
 */
export function QuestionCellDescription({
  description,
  truncated = false,
}: {
  description: string;
  truncated?: boolean;
}) {
  return (
    <>
      {description ? (
        <p className="question-description" style={{ whiteSpace: "pre-wrap" }}>
          {description}
        </p>
      ) : (
        <p>{NO_DESCRIPTION}</p>
      )}
      {truncated && <p>{TRUNCATED_NOTICE}</p>}
    </>
  );
}
