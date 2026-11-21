import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { FakeWebSocket } from "../test/fakeWebSocket";
import { PhaseSyncClient } from "./PhaseSyncClient";

function setup() {
  const handlers = {
    onSnapshot: vi.fn(),
    onPhaseChanged: vi.fn(),
    onGroupsUpdated: vi.fn(),
    onSessionInvalid: vi.fn(),
    onReplaced: vi.fn(),
  };
  const client = new PhaseSyncClient(handlers, { url: "ws://test/ws" });
  return { handlers, client };
}

describe("PhaseSyncClient", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    FakeWebSocket.install();
  });
  afterEach(() => {
    vi.useRealTimers();
    FakeWebSocket.restore();
  });

  it("連線後第一則訊息為 auth", () => {
    const { client } = setup();
    client.connect("tok");
    FakeWebSocket.last.simulateOpen();
    expect(FakeWebSocket.last.sentMessages()[0]).toEqual({ type: "auth", token: "tok" });
  });

  it("phase_changed 會呼叫 handler", () => {
    const { client, handlers } = setup();
    client.connect("tok");
    FakeWebSocket.last.simulateOpen();
    FakeWebSocket.last.simulateMessage({
      type: "phase_changed",
      phase: "ANSWERING",
      changedAt: "2026-11-21T09:30:00Z",
    });
    expect(handlers.onPhaseChanged).toHaveBeenCalledWith("ANSWERING", "2026-11-21T09:30:00Z");
  });

  it("snapshot 與 groups_updated 會分派", () => {
    const { client, handlers } = setup();
    client.connect("tok");
    FakeWebSocket.last.simulateOpen();
    FakeWebSocket.last.simulateMessage({ type: "snapshot", role: "student", phase: "PREPARING", group: "Group1" });
    FakeWebSocket.last.simulateMessage({ type: "groups_updated", groups: [{ code: "Group1", memberCount: 2 }] });
    expect(handlers.onSnapshot).toHaveBeenCalledTimes(1);
    expect(handlers.onGroupsUpdated).toHaveBeenCalledWith([{ code: "Group1", memberCount: 2 }]);
  });

  it("異常關閉會依 1、2、4 秒重連，累計超過 10 秒視為失效", () => {
    const { client, handlers } = setup();
    client.connect("tok");
    FakeWebSocket.last.simulateOpen();
    expect(FakeWebSocket.instances).toHaveLength(1);

    FakeWebSocket.last.simulateClose(1006);
    vi.advanceTimersByTime(999);
    expect(FakeWebSocket.instances).toHaveLength(1);
    vi.advanceTimersByTime(1);
    expect(FakeWebSocket.instances).toHaveLength(2);

    FakeWebSocket.last.simulateClose(1006); // 第 2 次，2 秒後
    vi.advanceTimersByTime(2000);
    expect(FakeWebSocket.instances).toHaveLength(3);

    FakeWebSocket.last.simulateClose(1006); // 第 3 次，4 秒後（累計 7 秒）
    vi.advanceTimersByTime(4000);
    expect(FakeWebSocket.instances).toHaveLength(4);
    expect(handlers.onSessionInvalid).not.toHaveBeenCalled();

    FakeWebSocket.last.simulateClose(1006); // 再等 4 秒會累計 11 秒 > 10 秒
    expect(handlers.onSessionInvalid).toHaveBeenCalledTimes(1);
    vi.advanceTimersByTime(10_000);
    expect(FakeWebSocket.instances).toHaveLength(4);
  });

  it("4401 呼叫 onSessionInvalid 且不重連", () => {
    const { client, handlers } = setup();
    client.connect("tok");
    FakeWebSocket.last.simulateOpen();
    FakeWebSocket.last.simulateClose(4401);
    vi.advanceTimersByTime(20_000);
    expect(handlers.onSessionInvalid).toHaveBeenCalledTimes(1);
    expect(FakeWebSocket.instances).toHaveLength(1);
  });

  it("4409 呼叫 onReplaced 且不重連", () => {
    const { client, handlers } = setup();
    client.connect("tok");
    FakeWebSocket.last.simulateOpen();
    FakeWebSocket.last.simulateClose(4409);
    vi.advanceTimersByTime(20_000);
    expect(handlers.onReplaced).toHaveBeenCalledTimes(1);
    expect(handlers.onSessionInvalid).not.toHaveBeenCalled();
    expect(FakeWebSocket.instances).toHaveLength(1);
  });

  it("每 20 秒送出 ping", () => {
    const { client } = setup();
    client.connect("tok");
    FakeWebSocket.last.simulateOpen();
    vi.advanceTimersByTime(20_000);
    expect(FakeWebSocket.last.sentMessages().at(-1)).toEqual({ type: "ping" });
  });

  it("close() 主動結束後不重連", () => {
    const { client, handlers } = setup();
    client.connect("tok");
    FakeWebSocket.last.simulateOpen();
    client.close();
    vi.advanceTimersByTime(20_000);
    expect(FakeWebSocket.instances).toHaveLength(1);
    expect(handlers.onSessionInvalid).not.toHaveBeenCalled();
  });
});
