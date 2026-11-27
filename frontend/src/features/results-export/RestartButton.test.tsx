import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Phase } from "../../api/types";
import { FakeWebSocket } from "../../test/fakeWebSocket";
import { callsTo, jsonResponse, routeFetch } from "../../test/exportFixtures";
import { renderWithSession } from "../../test/renderWithSession";
import { RestartButton } from "./RestartButton";

const trigger = () => screen.findByRole("button", { name: "重新開始" });

function renderAt(phase: Phase) {
  return renderWithSession(<RestartButton />, { role: "teacher", phase });
}

describe("RestartButton", () => {
  beforeEach(() => FakeWebSocket.install());
  afterEach(() => {
    FakeWebSocket.restore();
    vi.unstubAllGlobals();
  });

  it.each<[Phase, boolean]>([
    ["PREPARING", false],
    ["ANSWERING", false],
    ["ENDED", true],
    ["RESULT_PUBLISHED", true],
  ])("%s 時可按=%s", async (phase, enabled) => {
    renderAt(phase);
    await vi.waitFor(async () => expect((await trigger()).hasAttribute("disabled")).toBe(!enabled));
  });

  it("按下先顯示一則確認提示（含清除內容與無法復原），尚未送出請求", async () => {
    const fetchMock = routeFetch({});
    renderAt("RESULT_PUBLISHED");
    const btn = await trigger();
    await vi.waitFor(() => expect(btn).toBeEnabled());
    await userEvent.click(btn);

    const dialogs = screen.getAllByRole("dialog");
    expect(dialogs).toHaveLength(1);
    expect(dialogs[0]).toHaveTextContent("此操作無法復原");
    expect(dialogs[0]).toHaveTextContent("題目");
    expect(dialogs[0]).toHaveTextContent("組別");
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("取消不送請求、提示關閉、畫面不變", async () => {
    const fetchMock = routeFetch({});
    renderAt("ENDED");
    const btn = await trigger();
    await vi.waitFor(() => expect(btn).toBeEnabled());
    await userEvent.click(btn);
    await userEvent.click(screen.getByRole("button", { name: "取消" }));

    expect(screen.queryByRole("dialog")).toBeNull();
    expect(fetchMock).not.toHaveBeenCalled();
    expect(await trigger()).toBeEnabled();
  });

  it("確認才以 Bearer token POST /api/activity/phase/restart", async () => {
    const fetchMock = routeFetch({
      "POST /api/activity/phase/restart": () => jsonResponse(200, { accepted: true, phase: "PREPARING" }),
    });
    renderAt("RESULT_PUBLISHED");
    const btn = await trigger();
    await vi.waitFor(() => expect(btn).toBeEnabled());
    await userEvent.click(btn);
    await userEvent.click(screen.getByRole("button", { name: "確認重新開始" }));

    await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit & { headers: Record<string, string> }];
    expect(url).toBe("/api/activity/phase/restart");
    expect(init.method).toBe("POST");
    expect(init.headers.Authorization).toBe("Bearer t-token");
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it.each([
    ["RESTART_BLOCKED", "匯入或寫回進行中，請稍後再試"],
    ["RESTART_NOT_ALLOWED", "只有搶答結束後才能重新開始"],
  ])("伺服器回 %s 時顯示訊息", async (code, message) => {
    routeFetch({
      "POST /api/activity/phase/restart": () => jsonResponse(409, { error: { code, message } }),
    });
    renderAt("ENDED");
    const btn = await trigger();
    await vi.waitFor(() => expect(btn).toBeEnabled());
    await userEvent.click(btn);
    await userEvent.click(screen.getByRole("button", { name: "確認重新開始" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(message);
  });

  it("只有確認後才會有請求（取消後再開啟不會補送）", async () => {
    const fetchMock = routeFetch({});
    renderAt("ENDED");
    const btn = await trigger();
    await vi.waitFor(() => expect(btn).toBeEnabled());
    await userEvent.click(btn);
    await userEvent.click(screen.getByRole("button", { name: "取消" }));
    await userEvent.click(btn);
    expect(callsTo(fetchMock, "POST", "/api/activity/phase/restart")).toHaveLength(0);
  });
});
