import { act, screen } from "@testing-library/react";
import { createElement } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { View } from "../api/types";
import { useSession } from "../session/SessionProvider";
import { FakeWebSocket } from "../test/fakeWebSocket";
import { renderWithSession } from "../test/renderWithSession";
import { PhaseSyncClient } from "./PhaseSyncClient";

const ANSWERING: View = {
  role: "student",
  phase: "ANSWERING",
  group: "Group1",
  questions: [{ number: "1", cellCount: 1, cells: [{ index: 1, description: "敘述", descriptionTruncated: false }] }],
  ownSubmissions: [],
};
const ENDED: View = { role: "student", phase: "ENDED", group: "Group1", awaitingConfirmation: true };

describe("PhaseSyncClient：snapshot.view 與 view_updated 的分派", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    FakeWebSocket.install();
  });
  afterEach(() => {
    vi.useRealTimers();
    FakeWebSocket.restore();
  });

  it("view_updated 呼叫 onViewUpdated，並帶完整 view", () => {
    const onViewUpdated = vi.fn();
    const client = new PhaseSyncClient({ onViewUpdated }, { url: "ws://test/ws" });
    client.connect("tok");
    FakeWebSocket.last.simulateOpen();
    FakeWebSocket.last.simulateMessage({ type: "view_updated", view: ANSWERING });
    expect(onViewUpdated).toHaveBeenCalledTimes(1);
    expect(onViewUpdated).toHaveBeenCalledWith(ANSWERING);
  });

  it("snapshot 把含 view 的整則訊息交給 onSnapshot", () => {
    const onSnapshot = vi.fn();
    const client = new PhaseSyncClient({ onSnapshot }, { url: "ws://test/ws" });
    client.connect("tok");
    FakeWebSocket.last.simulateOpen();
    const msg = { type: "snapshot", role: "student", phase: "ANSWERING", group: "Group1", view: ANSWERING };
    FakeWebSocket.last.simulateMessage(msg);
    expect(onSnapshot).toHaveBeenCalledWith(msg);
  });

  it("沒有 onViewUpdated 處理器時收到 view_updated 不拋錯", () => {
    const client = new PhaseSyncClient({}, { url: "ws://test/ws" });
    client.connect("tok");
    FakeWebSocket.last.simulateOpen();
    expect(() => FakeWebSocket.last.simulateMessage({ type: "view_updated", view: ENDED })).not.toThrow();
  });
});

function Probe() {
  const s = useSession();
  return createElement("pre", { "data-testid": "probe" }, JSON.stringify({ phase: s.phase, view: s.view }));
}

function probe(): { phase: string | null; view: View | null } {
  return JSON.parse(screen.getByTestId("probe").textContent ?? "{}");
}

describe("SessionProvider：view 狀態", () => {
  beforeEach(() => FakeWebSocket.install());
  afterEach(() => FakeWebSocket.restore());

  function send(msg: unknown) {
    act(() => {
      FakeWebSocket.last.simulateOpen();
      FakeWebSocket.last.simulateMessage(msg);
    });
  }

  it("開始時 view 是 null", () => {
    renderWithSession(createElement(Probe), { role: "student", group: "Group1" });
    expect(probe().view).toBeNull();
  });

  it("snapshot 帶 view 時存入 view", () => {
    renderWithSession(createElement(Probe), { role: "student", group: "Group1" });
    send({ type: "snapshot", role: "student", phase: "ANSWERING", group: "Group1", view: ANSWERING });
    expect(probe()).toEqual({ phase: "ANSWERING", view: ANSWERING });
  });

  it("snapshot 沒有 view（舊伺服器）時 view 為 null，階段仍更新", () => {
    renderWithSession(createElement(Probe), { role: "student", group: "Group1" });
    send({ type: "snapshot", role: "student", phase: "ANSWERING", group: "Group1" });
    expect(probe()).toEqual({ phase: "ANSWERING", view: null });
  });

  it("view_updated 整份取代 view（不合併）", () => {
    renderWithSession(createElement(Probe), { role: "student", group: "Group1" });
    send({ type: "snapshot", role: "student", phase: "ANSWERING", group: "Group1", view: ANSWERING });
    send({ type: "view_updated", view: ENDED });
    expect(probe().view).toEqual(ENDED);
    expect(JSON.stringify(probe().view)).not.toContain("questions");
  });

  it("phase_changed 只更新階段、不動 view（view_updated 隨後才到）", () => {
    renderWithSession(createElement(Probe), { role: "student", group: "Group1" });
    send({ type: "snapshot", role: "student", phase: "ANSWERING", group: "Group1", view: ANSWERING });
    send({ type: "phase_changed", phase: "ENDED", changedAt: "2026-11-24T09:00:00Z" });
    expect(probe()).toEqual({ phase: "ENDED", view: ANSWERING });
  });

  it("老師的 snapshot 也帶 view", () => {
    renderWithSession(createElement(Probe), { role: "teacher" });
    const view: View = { role: "teacher", phase: "ANSWERING", groups: ["Group1"], board: [] };
    send({ type: "snapshot", role: "teacher", phase: "ANSWERING", groups: [], view });
    expect(probe()).toEqual({ phase: "ANSWERING", view });
  });
});
