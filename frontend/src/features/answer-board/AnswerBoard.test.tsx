import { screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import type { View } from "../../api/types";
import { FakeWebSocket } from "../../test/fakeWebSocket";
import { boardEntry, pushView, question, renderTeacher, submission } from "../../test/viewHelpers";
import { AnswerBoard } from "./AnswerBoard";

const GROUPS = ["Group1", "Group2", "Group3"];

function answering(board: ReturnType<typeof boardEntry>[], groups = GROUPS): View {
  return { role: "teacher", phase: "ANSWERING", groups, board };
}

describe("AnswerBoard：每題 × 每組的作答狀況（US4）", () => {
  beforeEach(() => FakeWebSocket.install());
  afterEach(() => FakeWebSocket.restore());

  it("每題列出題號、各格敘述與所有組別（含未送出）", () => {
    const view = answering([
      boardEntry(question("1", ["敘述一", "敘述二"]), [submission("Group2", 1, ["甲", "乙"])]),
      boardEntry(question("2", ["敘述三"])),
    ]);
    renderTeacher(<AnswerBoard />, "ANSWERING", view);

    const q1 = screen.getByTestId("board-1");
    expect(within(q1).getByText("題號 1")).toBeInTheDocument();
    expect(within(q1).getByText("敘述一")).toBeInTheDocument();
    expect(within(q1).getByText("敘述二")).toBeInTheDocument();
    for (const g of GROUPS) expect(within(q1).getByTestId(`board-row-1-${g}`)).toBeInTheDocument();
    expect(within(q1).getByTestId("board-row-1-Group1")).toHaveTextContent("未送出");
    expect(within(q1).getByTestId("board-row-1-Group3")).toHaveTextContent("未送出");
    expect(within(q1).getByTestId("board-row-1-Group2")).not.toHaveTextContent("未送出");

    const q2 = screen.getByTestId("board-2");
    for (const g of GROUPS) expect(within(q2).getByTestId(`board-row-2-${g}`)).toHaveTextContent("未送出");
  });

  it("已送出的組顯示答案與順位，並依順位排列（順位 1 在最上面）", () => {
    const view = answering([
      boardEntry(question("1", ["敘述一", "敘述二"]), [
        submission("Group3", 1, ["三甲", "三乙"]),
        submission("Group1", 2, ["一甲", "一乙"]),
      ]),
    ]);
    renderTeacher(<AnswerBoard />, "ANSWERING", view);

    const rows = within(screen.getByTestId("board-1")).getAllByTestId(/^board-row-1-/);
    expect(rows.map((r) => r.getAttribute("data-testid"))).toEqual([
      "board-row-1-Group3",
      "board-row-1-Group1",
      "board-row-1-Group2", // 未送出的排在已送出之後
    ]);
    expect(rows[0]).toHaveTextContent("順位 1");
    expect(rows[0]).toHaveTextContent("Group3");
    expect(within(rows[0]).getByTestId("board-answer-1-Group3-1")).toHaveTextContent("三甲");
    expect(within(rows[0]).getByTestId("board-answer-1-Group3-2")).toHaveTextContent("三乙");
    expect(rows[1]).toHaveTextContent("順位 2");
    expect(rows[2]).toHaveTextContent("未送出");
  });

  it("題目依 board 的順序顯示", () => {
    const view = answering([
      boardEntry(question("2", ["b"])),
      boardEntry(question("1", ["a"])),
    ]);
    renderTeacher(<AnswerBoard />, "ANSWERING", view);
    expect(screen.getAllByTestId(/^board-\d+$/).map((e) => e.getAttribute("data-testid"))).toEqual([
      "board-2",
      "board-1",
    ]);
  });

  it("收到新的 view 後更新（新送出的組出現、順位依伺服器）", () => {
    const first = answering([boardEntry(question("1", ["a"]), [submission("Group2", 1, ["甲"])])]);
    renderTeacher(<AnswerBoard />, "ANSWERING", first);
    expect(screen.getByTestId("board-row-1-Group1")).toHaveTextContent("未送出");

    pushView(
      answering([
        boardEntry(question("1", ["a"]), [submission("Group2", 1, ["甲"]), submission("Group1", 2, ["乙"])]),
      ]),
    );
    expect(screen.getByTestId("board-row-1-Group1")).toHaveTextContent("順位 2");
    expect(screen.getByTestId("board-row-1-Group1")).not.toHaveTextContent("未送出");
  });

  it("答案與敘述都以純文字顯示：標籤、Markdown、網址原樣、保留換行", () => {
    const nasty = "<script>alert(1)</script> <b>粗</b>\n**x** https://example.com";
    const view = answering([
      boardEntry(question("1", [nasty]), [submission("Group1", 1, [nasty])]),
    ]);
    renderTeacher(<AnswerBoard />, "ANSWERING", view);
    const board = screen.getByTestId("board-1");
    expect(screen.getByTestId("board-answer-1-Group1-1").textContent).toBe(nasty);
    expect(board.querySelector(".question-description")?.textContent).toBe(nasty);
    expect(board.querySelector("script, b, a")).toBeNull();
    expect(screen.getByTestId("board-answer-1-Group1-1")).toHaveStyle({ whiteSpace: "pre-wrap" });
  });

  it("不是老師的作答狀況 view（準備中）時不顯示任何內容", () => {
    const view: View = { role: "teacher", phase: "PREPARING" };
    const { container } = renderTeacher(<AnswerBoard />, "PREPARING", view);
    expect(container.querySelector("[data-testid^='board-']")).toBeNull();
  });

  it("已結束與結果已公布階段也顯示作答狀況", () => {
    const board = [boardEntry(question("1", ["a"]), [submission("Group1", 1, ["甲"])])];
    renderTeacher(<AnswerBoard />, "ENDED", {
      role: "teacher",
      phase: "ENDED",
      groups: GROUPS,
      board,
      decisions: [{ questionNumber: "1", kind: "WINNER", winnerGroup: "Group1", isDefault: true }],
    });
    expect(screen.getByTestId("board-row-1-Group1")).toHaveTextContent("順位 1");
  });
});
