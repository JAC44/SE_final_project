import { screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import type { View } from "../../api/types";
import { FakeWebSocket } from "../../test/fakeWebSocket";
import { pushPhase, pushView, question, renderStudent, studentAnswering } from "../../test/viewHelpers";
import { StudentActivityPage } from "./StudentActivityPage";

const ENDED: View = { role: "student", phase: "ENDED", group: "Group1", awaitingConfirmation: true };

describe("學生畫面：已結束只顯示「老師確認中」（FR-018、clarify Q2）", () => {
  beforeEach(() => FakeWebSocket.install());
  afterEach(() => FakeWebSocket.restore());

  it("顯示「老師確認中」，沒有題目、表單或任何答案", () => {
    renderStudent(<StudentActivityPage />, "Group1", "ENDED", ENDED);
    expect(screen.getByText("老師確認中")).toBeInTheDocument();
    expect(screen.getByTestId("phase-badge")).toHaveTextContent("已結束");
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
    expect(screen.queryByText(/第 1 格/)).not.toBeInTheDocument();
    expect(screen.queryByText(/本組已送出/)).not.toBeInTheDocument();
  });

  it("搶答中本組已送出答案，結束後連本組答案也不顯示", () => {
    const own = [{ questionNumber: "1", answers: ["SECRET-OWN-答案"] }];
    renderStudent(
      <StudentActivityPage />,
      "Group1",
      "ANSWERING",
      studentAnswering("Group1", [question("1", ["敘述"])], own),
    );
    expect(screen.getByText("SECRET-OWN-答案")).toBeInTheDocument();

    // phase_changed 先到、view_updated 稍後：兩個時間點都不能顯示任何作答
    pushPhase("ENDED");
    expect(screen.getByText("老師確認中")).toBeInTheDocument();
    expect(screen.queryByText(/SECRET-OWN/)).not.toBeInTheDocument();
    pushView(ENDED);
    expect(screen.getByText("老師確認中")).toBeInTheDocument();
    expect(screen.queryByText(/SECRET-OWN/)).not.toBeInTheDocument();
  });

  it("即使 view 夾帶了答案欄位（防禦性），畫面也不顯示", () => {
    const leaky = {
      ...ENDED,
      ownSubmissions: [{ questionNumber: "1", answers: ["SECRET-LEAK"] }],
      results: [{ question: question("1", ["x"]), decision: { kind: "NO_CORRECT", winnerGroup: null }, submissions: [] }],
      questions: [question("1", ["洩漏的題目"])],
    } as unknown as View;
    renderStudent(<StudentActivityPage />, "Group1", "ENDED", leaky);
    expect(screen.getByText("老師確認中")).toBeInTheDocument();
    expect(document.body.textContent).not.toContain("SECRET-LEAK");
    expect(document.body.textContent).not.toContain("洩漏的題目");
  });

  it("view 還是 null 時階段是已結束，仍顯示「老師確認中」", () => {
    renderStudent(<StudentActivityPage />, "Group1", "ENDED");
    expect(screen.getByText("老師確認中")).toBeInTheDocument();
  });
});
