import { screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import type { View } from "../../api/types";
import { FakeWebSocket } from "../../test/fakeWebSocket";
import { pushPhase, pushView, question, renderStudent, studentAnswering } from "../../test/viewHelpers";
import { StudentActivityPage } from "./StudentActivityPage";

const NASTY = "<script>alert(1)</script>\n<b>粗</b> **Markdown** https://example.com\n第三行";

describe("StudentActivityPage：題目下發（US1）", () => {
  beforeEach(() => FakeWebSocket.install());
  afterEach(() => FakeWebSocket.restore());

  it("準備中只顯示組別與階段，沒有題目", () => {
    const view: View = { role: "student", phase: "PREPARING", group: "Group1" };
    renderStudent(<StudentActivityPage />, "Group1", "PREPARING", view);
    expect(screen.getByTestId("student-group")).toHaveTextContent("Group1");
    expect(screen.getByTestId("phase-badge")).toHaveTextContent("準備中");
    expect(screen.getByText("等待老師開啟搶答")).toBeInTheDocument();
    expect(screen.queryByText(/第 1 格/)).not.toBeInTheDocument();
    expect(screen.queryByText(/題號/)).not.toBeInTheDocument();
  });

  it("搶答中依 view 列出題號、每格標籤與敘述", () => {
    const view = studentAnswering("Group1", [
      question("1", ["第一題第一格", "第一題第二格"]),
      question("2", ["第二題"]),
    ]);
    renderStudent(<StudentActivityPage />, "Group1", "ANSWERING", view);

    const q1 = screen.getByTestId("question-1");
    expect(within(q1).getByText("題號 1")).toBeInTheDocument();
    expect(within(q1).getByText("第 1 格")).toBeInTheDocument();
    expect(within(q1).getByText("第 2 格")).toBeInTheDocument();
    expect(within(q1).getByText("第一題第一格")).toBeInTheDocument();
    expect(within(q1).getByText("第一題第二格")).toBeInTheDocument();
    const q2 = screen.getByTestId("question-2");
    expect(within(q2).getByText("第二題")).toBeInTheDocument();
    expect(within(q2).queryByText("第 2 格")).not.toBeInTheDocument();
  });

  it("題目依 view 的順序顯示（不重新排序）", () => {
    renderStudent(
      <StudentActivityPage />,
      "Group1",
      "ANSWERING",
      studentAnswering("Group1", [question("3", ["c"]), question("1", ["a"]), question("2", ["b"])]),
    );
    const order = screen.getAllByTestId(/^question-/).map((el) => el.getAttribute("data-testid"));
    expect(order).toEqual(["question-3", "question-1", "question-2"]);
  });

  it("敘述中的標籤、Markdown、網址與換行都原樣顯示為純文字", () => {
    renderStudent(
      <StudentActivityPage />,
      "Group1",
      "ANSWERING",
      studentAnswering("Group1", [question("1", [NASTY])]),
    );
    const p = screen.getByTestId("question-1").querySelector(".question-description");
    expect(p?.textContent).toBe(NASTY);
    expect(p).toHaveStyle({ whiteSpace: "pre-wrap" });
    const page = screen.getByTestId("question-1");
    expect(page.querySelector("script")).toBeNull();
    expect(page.querySelector(".question-description b")).toBeNull();
    expect(page.querySelector("a")).toBeNull();
  });

  it("空敘述顯示「（無題目敘述）」；已截斷顯示截斷標示", () => {
    renderStudent(
      <StudentActivityPage />,
      "Group1",
      "ANSWERING",
      studentAnswering("Group1", [question("1", [""]), question("2", ["很長"], true)]),
    );
    expect(within(screen.getByTestId("question-1")).getByText("（無題目敘述）")).toBeInTheDocument();
    expect(within(screen.getByTestId("question-2")).getByText("…（已截斷，只顯示前 500 字）")).toBeInTheDocument();
    expect(within(screen.getByTestId("question-1")).queryByText(/已截斷/)).not.toBeInTheDocument();
  });

  it("學生端的敘述 DOM 與老師匯入畫面（003）相同：同一個 p.question-description", () => {
    renderStudent(
      <StudentActivityPage />,
      "Group1",
      "ANSWERING",
      studentAnswering("Group1", [question("1", ["敘述\n第二行"])]),
    );
    const p = screen.getByTestId("question-1").querySelector(".question-description");
    expect(p?.outerHTML).toBe(
      '<p class="question-description" style="white-space: pre-wrap;">敘述\n第二行</p>',
    );
  });

  it("view 還是 null（尚未收到 snapshot.view）時，phase_changed 照常顯示新階段、不拋錯", () => {
    renderStudent(<StudentActivityPage />, "Group1", "PREPARING");
    pushPhase("ANSWERING");
    expect(screen.getByTestId("phase-badge")).toHaveTextContent("搶答中");
    expect(screen.getByText("搶答進行中")).toBeInTheDocument();
    expect(screen.queryByText(/第 1 格/)).not.toBeInTheDocument();
  });

  it("view_updated 到達後立即顯示題目", () => {
    renderStudent(<StudentActivityPage />, "Group1", "PREPARING");
    pushPhase("ANSWERING");
    pushView(studentAnswering("Group1", [question("1", ["新題目"])]));
    expect(screen.getByText("新題目")).toBeInTheDocument();
  });
});
