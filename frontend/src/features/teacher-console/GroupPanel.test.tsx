import { act, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Phase } from "../../api/types";
import { FakeWebSocket } from "../../test/fakeWebSocket";
import { mockFetchOnce, renderWithSession } from "../../test/renderWithSession";
import { GroupPanel } from "./GroupPanel";

const GROUPS = [
  { code: "Group1", memberCount: 2 },
  { code: "Group2", memberCount: 0 },
];

function setup(phase: Phase = "PREPARING") {
  return renderWithSession(<GroupPanel />, { role: "teacher", phase, groups: GROUPS });
}

describe("GroupPanel", () => {
  beforeEach(() => FakeWebSocket.install());
  afterEach(() => {
    FakeWebSocket.restore();
    vi.unstubAllGlobals();
  });

  it("顯示代碼與人數，並隨 groups_updated 更新", async () => {
    setup();
    expect(await screen.findByLabelText("Group1 人數")).toHaveTextContent("2 人");
    act(() => {
      FakeWebSocket.last.simulateMessage({
        type: "groups_updated",
        groups: [{ code: "Group1", memberCount: 5 }, { code: "TeamA", memberCount: 1 }],
      });
    });
    expect(screen.getByLabelText("Group1 人數")).toHaveTextContent("5 人");
    expect(screen.getByText("TeamA")).toBeInTheDocument();
    expect(screen.queryByText("Group2")).not.toBeInTheDocument();
  });

  it("新增呼叫 POST /api/groups", async () => {
    const fetchMock = mockFetchOnce(201, { groups: GROUPS });
    setup();
    await userEvent.type(await screen.findByLabelText("新增組別代碼"), "TeamA");
    await userEvent.click(screen.getByRole("button", { name: "新增組別" }));
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/groups");
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body)).toEqual({ code: "TeamA" });
  });

  it("改名先出現確認對話框（含人數與提示），確認後呼叫 PATCH", async () => {
    const fetchMock = mockFetchOnce(200, { groups: GROUPS, kickedMembers: 2 });
    setup();
    await userEvent.click(await screen.findByRole("button", { name: "改名 Group1" }));
    await userEvent.type(screen.getByLabelText("新代碼"), "TeamC");
    await userEvent.click(screen.getByRole("button", { name: "送出改名" }));
    const dialog = screen.getByRole("dialog");
    expect(dialog).toHaveTextContent("2 人");
    expect(dialog).toHaveTextContent("已連線學生會被踢回加入畫面");
    expect(fetchMock).not.toHaveBeenCalled();
    await userEvent.click(within(dialog).getByRole("button", { name: "確認" }));
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/groups/Group1");
    expect(init.method).toBe("PATCH");
    expect(JSON.parse(init.body)).toEqual({ newCode: "TeamC" });
  });

  it("移除確認後呼叫 DELETE；取消則不呼叫 API", async () => {
    const fetchMock = mockFetchOnce(200, { groups: GROUPS, kickedMembers: 2 });
    setup();
    await userEvent.click(await screen.findByRole("button", { name: "移除 Group1" }));
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "取消" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalled();

    await userEvent.click(screen.getByRole("button", { name: "移除 Group1" }));
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "確認" }));
    expect(fetchMock.mock.calls[0][1].method).toBe("DELETE");
  });

  it.each([
    ["PHASE_LOCKED", 409, "只有在「準備中」才能修改組別代碼"],
    ["DUPLICATE_GROUP_CODE", 409, "組別代碼已存在"],
    ["INVALID_GROUP_CODE", 422, "組別代碼不可空白，且長度不可超過 32 字"],
  ])("%s 顯示其訊息", async (code, status, message) => {
    mockFetchOnce(status, { error: { code, message } });
    setup();
    await userEvent.type(await screen.findByLabelText("新增組別代碼"), "X");
    await userEvent.click(screen.getByRole("button", { name: "新增組別" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(message);
  });

  it.each<Phase>(["ANSWERING", "ENDED", "RESULT_PUBLISHED"])("%s 時編輯控制項停用", async (phase) => {
    setup(phase);
    await vi.waitFor(() => expect(screen.getByRole("button", { name: "新增組別" })).toBeDisabled());
    expect(screen.getByLabelText("新增組別代碼")).toBeDisabled();
    expect(screen.getByRole("button", { name: "改名 Group1" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "移除 Group1" })).toBeDisabled();
  });
});
