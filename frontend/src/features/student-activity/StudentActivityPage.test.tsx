import { act, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { FakeWebSocket } from "../../test/fakeWebSocket";
import { renderWithSession } from "../../test/renderWithSession";
import { StudentActivityPage } from "./StudentActivityPage";

describe("StudentActivityPage", () => {
  beforeEach(() => FakeWebSocket.install());
  afterEach(() => FakeWebSocket.restore());

  it("顯示所屬組別、階段與說明，不含其他組別", async () => {
    renderWithSession(<StudentActivityPage />, { role: "student", group: "Group2" });
    expect(await screen.findByTestId("student-group")).toHaveTextContent("Group2");
    expect(screen.getByTestId("phase-badge")).toHaveTextContent("準備中");
    expect(screen.getByText("等待老師開啟搶答")).toBeInTheDocument();
    expect(screen.queryByText(/Group1\b/)).not.toBeInTheDocument();
  });

  it("收到 phase_changed 後畫面更新為新階段", async () => {
    renderWithSession(<StudentActivityPage />, { role: "student", group: "Group2" });
    await screen.findByTestId("student-group");
    act(() => {
      FakeWebSocket.last.simulateOpen();
      FakeWebSocket.last.simulateMessage({
        type: "phase_changed",
        phase: "ANSWERING",
        changedAt: "2026-11-21T09:30:00Z",
      });
    });
    expect(screen.getByTestId("phase-badge")).toHaveTextContent("搶答中");
  });
});
