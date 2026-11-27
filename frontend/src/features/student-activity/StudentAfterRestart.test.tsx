import { screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { View } from "../../api/types";
import { StudentEntry } from "../../App";
import { FakeWebSocket } from "../../test/fakeWebSocket";
import { pushPhase, pushView, question, renderStudent, resultView, submission } from "../../test/viewHelpers";

const OLD_RESULT: View = {
  role: "student",
  phase: "RESULT_PUBLISHED",
  group: "Group1",
  results: [
    resultView(
      question("1", ["上一場的敘述"]),
      { kind: "WINNER", winnerGroup: "Group1" },
      [submission("Group1", 1, ["上一場的答案"])],
    ),
  ],
};

describe("學生在老師重新開始之後", () => {
  beforeEach(() => FakeWebSocket.install());
  afterEach(() => FakeWebSocket.restore());

  it("仍顯示原組別與「準備中」，不回到加入畫面、不顯示上一場結果", async () => {
    renderStudent(<StudentEntry />, "Group1", "RESULT_PUBLISHED", OLD_RESULT);
    expect(await screen.findByText("上一場的答案")).toBeInTheDocument();

    pushPhase("PREPARING");
    pushView({ role: "student", phase: "PREPARING", group: "Group1" });

    expect(screen.getByTestId("student-group")).toHaveTextContent("Group1");
    expect(screen.getByText("等待老師開啟搶答")).toBeInTheDocument();
    expect(screen.queryByText("上一場的答案")).toBeNull();
    expect(screen.queryByText("上一場的敘述")).toBeNull();
    // 沒有被導回加入畫面
    expect(screen.queryByRole("heading", { name: "加入組別" })).toBeNull();
    expect(screen.queryByRole("button", { name: "加入" })).toBeNull();
  });

  it("沒有收到 view_updated 時（只收到 phase_changed）也不會失去組別顯示", async () => {
    renderStudent(<StudentEntry />, "Group1", "RESULT_PUBLISHED", OLD_RESULT);
    await screen.findByText("上一場的答案");

    pushPhase("PREPARING");

    expect(screen.getByTestId("student-group")).toHaveTextContent("Group1");
    expect(screen.queryByText("上一場的答案")).toBeNull();
  });

  it("連線未被關閉：重新開始沒有 kicked，也沒有重新連線", async () => {
    renderStudent(<StudentEntry />, "Group2", "ENDED", {
      role: "student",
      phase: "ENDED",
      group: "Group2",
      awaitingConfirmation: true,
    });
    const before = FakeWebSocket.instances.length;
    pushPhase("PREPARING");
    pushView({ role: "student", phase: "PREPARING", group: "Group2" });
    expect(FakeWebSocket.instances.length).toBe(before);
    expect(screen.getByTestId("student-group")).toHaveTextContent("Group2");
  });
});
