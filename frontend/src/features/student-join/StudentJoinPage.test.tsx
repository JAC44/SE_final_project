import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { StudentEntry } from "../../App";
import { SessionProvider } from "../../session/SessionProvider";
import { FakeWebSocket } from "../../test/fakeWebSocket";
import { mockFetchOnce } from "../../test/renderWithSession";

function renderEntry() {
  return render(
    <SessionProvider>
      <StudentEntry />
    </SessionProvider>,
  );
}

describe("StudentJoinPage", () => {
  beforeEach(() => FakeWebSocket.install());
  afterEach(() => {
    FakeWebSocket.restore();
    vi.unstubAllGlobals();
  });

  it("空白送出顯示「請輸入組別代碼」且不呼叫 API", async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    renderEntry();
    await userEvent.type(screen.getByLabelText("組別代碼"), "   ");
    await userEvent.click(screen.getByRole("button", { name: "加入" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("請輸入組別代碼");
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("API 回 GROUP_NOT_FOUND 時顯示其 message", async () => {
    mockFetchOnce(404, { error: { code: "GROUP_NOT_FOUND", message: "組別代碼不存在，請確認後重新輸入" } });
    renderEntry();
    await userEvent.type(screen.getByLabelText("組別代碼"), "Group99");
    await userEvent.click(screen.getByRole("button", { name: "加入" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("組別代碼不存在，請確認後重新輸入");
  });

  it("成功後顯示組別與階段，不顯示其他組別", async () => {
    mockFetchOnce(200, { sessionToken: "tok", role: "student", group: "Group3", phase: "PREPARING" });
    renderEntry();
    await userEvent.type(screen.getByLabelText("組別代碼"), " group3 ");
    await userEvent.click(screen.getByRole("button", { name: "加入" }));
    expect(await screen.findByTestId("student-group")).toHaveTextContent("Group3");
    expect(screen.getByTestId("phase-badge")).toHaveTextContent("準備中");
    expect(screen.queryByText(/Group[124-9]\b/)).not.toBeInTheDocument();
  });
});
