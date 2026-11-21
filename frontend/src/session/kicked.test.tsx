import { act, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { StudentEntry } from "../App";
import { FakeWebSocket } from "../test/fakeWebSocket";
import { renderWithSession } from "../test/renderWithSession";

describe("被踢回", () => {
  beforeEach(() => FakeWebSocket.install());
  afterEach(() => {
    vi.useRealTimers();
    FakeWebSocket.restore();
  });

  it("kicked（GROUP_RENAMED）加 4410：回到加入畫面、顯示提示、身分清除、不再重連", async () => {
    renderWithSession(<StudentEntry />, { role: "student", group: "Group1" });
    expect(await screen.findByTestId("student-group")).toHaveTextContent("Group1");

    vi.useFakeTimers();
    act(() => {
      const ws = FakeWebSocket.last;
      ws.simulateOpen();
      ws.simulateMessage({
        type: "kicked",
        reason: "GROUP_RENAMED",
        newCode: "TeamC",
        message: "組別代碼已變更為 TeamC，請以新代碼重新加入",
      });
      ws.simulateClose(4410);
    });
    expect(screen.getByRole("heading", { name: "加入組別" })).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("組別代碼已變更為 TeamC，請以新代碼重新加入");
    expect(screen.queryByTestId("student-group")).not.toBeInTheDocument();
    expect(screen.getByLabelText("組別代碼")).toHaveValue("");

    act(() => {
      vi.advanceTimersByTime(30_000);
    });
    expect(FakeWebSocket.instances).toHaveLength(1);
  });

  it("只收到 4410 沒有 kicked：顯示預設提示", async () => {
    renderWithSession(<StudentEntry />, { role: "student", group: "Group1" });
    await screen.findByTestId("student-group");
    act(() => {
      FakeWebSocket.last.simulateOpen();
      FakeWebSocket.last.simulateClose(4410);
    });
    expect(screen.getByRole("heading", { name: "加入組別" })).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("所屬組別已變更，請重新加入");
    expect(FakeWebSocket.instances).toHaveLength(1);
  });
});
