import { render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import type { ResultView, View } from "../../api/types";
import { StudentActivityPage } from "../../features/student-activity/StudentActivityPage";
import { FakeWebSocket } from "../../test/fakeWebSocket";
import { question, renderStudent, resultView, submission } from "../../test/viewHelpers";
import { PublishedResults } from "./PublishedResults";

const NASTY = "<script>alert(1)</script> <b>粗</b>\n**x** https://example.com";

// 題 1：改選後勝出組是 Group3（順位 3），不是順位 1 的 Group2；題 2 無人答對
const RESULTS: ResultView[] = [
  resultView(question("1", ["敘述一", "敘述二"]), { kind: "WINNER", winnerGroup: "Group3" }, [
    submission("Group2", 1, ["二甲", "二乙"]),
    submission("Group1", 2, ["一甲", "一乙"]),
    submission("Group3", 3, ["三甲", "三乙"]),
  ]),
  resultView(question("2", ["敘述三"]), { kind: "NO_CORRECT", winnerGroup: null }, [
    submission("Group1", 1, ["錯的"]),
  ]),
  resultView(question("3", [""]), { kind: "NO_CORRECT", winnerGroup: null }, []),
];

describe("PublishedResults：公布結果（學生與老師共用）", () => {
  it("每題顯示題號與各格敘述", () => {
    render(<PublishedResults results={RESULTS} />);
    const q1 = screen.getByTestId("result-1");
    expect(within(q1).getByText("題號 1")).toBeInTheDocument();
    expect(within(q1).getByText("敘述一")).toBeInTheDocument();
    expect(within(q1).getByText("敘述二")).toBeInTheDocument();
    expect(within(screen.getByTestId("result-3")).getByText("（無題目敘述）")).toBeInTheDocument();
  });

  it("勝出組取自伺服器的 decision（改選後的 Group3），不是順位 1 的組", () => {
    render(<PublishedResults results={RESULTS} />);
    expect(screen.getByTestId("decision-1")).toHaveTextContent("勝出組：Group3");
    expect(screen.getByTestId("decision-1")).not.toHaveTextContent("Group2");
  });

  it("「無人答對」顯示為無人答對，即使有組別送出過答案", () => {
    render(<PublishedResults results={RESULTS} />);
    expect(screen.getByTestId("decision-2")).toHaveTextContent("無人答對");
    expect(screen.getByTestId("decision-3")).toHaveTextContent("無人答對");
    expect(screen.getByTestId("decision-2")).not.toHaveTextContent("勝出組");
  });

  it("每組的答案與順位取自伺服器，依順位排列", () => {
    render(<PublishedResults results={RESULTS} />);
    const rows = within(screen.getByTestId("result-1")).getAllByTestId(/^result-row-1-/);
    expect(rows.map((r) => r.getAttribute("data-testid"))).toEqual([
      "result-row-1-Group2",
      "result-row-1-Group1",
      "result-row-1-Group3",
    ]);
    expect(rows[0]).toHaveTextContent("順位 1");
    expect(rows[1]).toHaveTextContent("順位 2");
    expect(rows[2]).toHaveTextContent("順位 3");
    expect(screen.getByTestId("result-answer-1-Group3-1")).toHaveTextContent("三甲");
    expect(screen.getByTestId("result-answer-1-Group3-2")).toHaveTextContent("三乙");
  });

  it("順位數字直接顯示伺服器給的值（不是畫面上的位置）", () => {
    const odd = [
      resultView(question("1", ["x"]), { kind: "WINNER", winnerGroup: "Group1" }, [
        submission("Group1", 4, ["a"]),
        submission("Group2", 7, ["b"]),
      ]),
    ];
    render(<PublishedResults results={odd} />);
    expect(screen.getByTestId("result-row-1-Group1")).toHaveTextContent("順位 4");
    expect(screen.getByTestId("result-row-1-Group2")).toHaveTextContent("順位 7");
  });

  it("沒有人送出的題目顯示無人送出", () => {
    render(<PublishedResults results={RESULTS} />);
    expect(screen.getByTestId("result-3")).toHaveTextContent("沒有組別送出答案");
  });

  it("答案與敘述全部是純文字：標籤、Markdown、網址原樣，沒有 b／a／script", () => {
    const results = [
      resultView(question("1", [NASTY]), { kind: "WINNER", winnerGroup: "Group1" }, [
        submission("Group1", 1, [NASTY]),
      ]),
    ];
    render(<PublishedResults results={results} />);
    const root = screen.getByTestId("result-1");
    expect(screen.getByTestId("result-answer-1-Group1-1").textContent).toBe(NASTY);
    expect(root.querySelector(".question-description")?.textContent).toBe(NASTY);
    expect(root.querySelector("script, b, a")).toBeNull();
    expect(screen.getByTestId("result-answer-1-Group1-1")).toHaveStyle({ whiteSpace: "pre-wrap" });
  });
});

describe("學生畫面：結果已公布", () => {
  beforeEach(() => FakeWebSocket.install());
  afterEach(() => FakeWebSocket.restore());

  it("以 view.results 顯示公布結果（與共用元件相同的內容）", () => {
    const view: View = { role: "student", phase: "RESULT_PUBLISHED", group: "Group1", results: RESULTS };
    renderStudent(<StudentActivityPage />, "Group1", "RESULT_PUBLISHED", view);
    expect(screen.getByTestId("phase-badge")).toHaveTextContent("結果已公布");
    expect(screen.getByTestId("decision-1")).toHaveTextContent("勝出組：Group3");
    expect(screen.getByTestId("result-row-1-Group2")).toHaveTextContent("順位 1");
  });
});
