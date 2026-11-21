import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { TeacherEntry } from "../../App";
import { SessionProvider } from "../../session/SessionProvider";
import { FakeWebSocket } from "../../test/fakeWebSocket";
import { mockFetchOnce } from "../../test/renderWithSession";

function renderEntry() {
  return render(
    <SessionProvider>
      <TeacherEntry />
    </SessionProvider>,
  );
}

describe("TeacherLoginPage", () => {
  beforeEach(() => FakeWebSocket.install());
  afterEach(() => {
    FakeWebSocket.restore();
    vi.unstubAllGlobals();
  });

  it("錯誤帳密顯示訊息並留在登入畫面", async () => {
    mockFetchOnce(401, { error: { code: "INVALID_CREDENTIALS", message: "帳號或密碼錯誤" } });
    renderEntry();
    await userEvent.type(screen.getByLabelText("帳號"), "T001");
    await userEvent.type(screen.getByLabelText("密碼"), "bad");
    await userEvent.click(screen.getByRole("button", { name: "登入" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("帳號或密碼錯誤");
    expect(screen.getByRole("heading", { name: "老師登入" })).toBeInTheDocument();
  });

  it("成功後顯示控制台與「準備中」", async () => {
    const fetchMock = mockFetchOnce(200, {
      sessionToken: "tok",
      role: "teacher",
      phase: "PREPARING",
      groups: [{ code: "Group1", memberCount: 0 }],
    });
    renderEntry();
    await userEvent.type(screen.getByLabelText("帳號"), "T001");
    await userEvent.type(screen.getByLabelText("密碼"), "T001");
    await userEvent.click(screen.getByRole("button", { name: "登入" }));
    expect(await screen.findByRole("heading", { name: "老師控制台" })).toBeInTheDocument();
    expect(screen.getByTestId("phase-badge")).toHaveTextContent("準備中");
    const init = fetchMock.mock.calls[0][1];
    expect(init.credentials).toBe("omit");
    await waitFor(() => expect(FakeWebSocket.instances).toHaveLength(1));
  });
});
