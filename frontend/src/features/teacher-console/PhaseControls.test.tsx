import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Phase } from "../../api/types";
import { FakeWebSocket } from "../../test/fakeWebSocket";
import { mockFetchOnce, renderWithSession } from "../../test/renderWithSession";
import { PhaseControls } from "./PhaseControls";

const open = () => screen.findByRole("button", { name: "開啟搶答" });
const end = () => screen.findByRole("button", { name: "結束搶答" });

describe("PhaseControls", () => {
  beforeEach(() => FakeWebSocket.install());
  afterEach(() => {
    FakeWebSocket.restore();
    vi.unstubAllGlobals();
  });

  it.each<[Phase, boolean, boolean]>([
    ["PREPARING", true, false],
    ["ANSWERING", false, true],
    ["ENDED", false, false],
    ["RESULT_PUBLISHED", false, false],
  ])("%s 時 開啟=%s 結束=%s 可按", async (phase, canOpen, canEnd) => {
    renderWithSession(<PhaseControls />, { role: "teacher", phase });
    await vi.waitFor(async () => {
      expect((await open()).hasAttribute("disabled")).toBe(!canOpen);
      expect((await end()).hasAttribute("disabled")).toBe(!canEnd);
    });
  });

  it("NO_QUESTIONS 時顯示其訊息，並以 Bearer token 呼叫 API", async () => {
    const fetchMock = mockFetchOnce(409, {
      error: { code: "NO_QUESTIONS", message: "尚未匯入題目，無法開啟搶答" },
    });
    renderWithSession(<PhaseControls />, { role: "teacher", phase: "PREPARING" });
    const btn = await open();
    await vi.waitFor(() => expect(btn).toBeEnabled());
    await userEvent.click(btn);
    expect(await screen.findByRole("alert")).toHaveTextContent("尚未匯入題目，無法開啟搶答");
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/activity/phase/open-answering");
    expect(init.headers.Authorization).toBe("Bearer t-token");
  });
});
