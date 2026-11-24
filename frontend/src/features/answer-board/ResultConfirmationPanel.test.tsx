import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { DecisionView, View } from "../../api/types";
import { FakeWebSocket } from "../../test/fakeWebSocket";
import { boardEntry, pushView, question, renderTeacher, submission } from "../../test/viewHelpers";
import { ResultConfirmationPanel } from "./ResultConfirmationPanel";

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

interface Call {
  url: string;
  method: string;
  headers: Record<string, string>;
  body: unknown;
}

function mockFetch(respond: (call: Call) => Response = () => json(200, { changed: true })) {
  const calls: Call[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init: RequestInit = {}) => {
      const call: Call = {
        url,
        method: init.method ?? "GET",
        headers: (init.headers ?? {}) as Record<string, string>,
        body: init.body ? JSON.parse(String(init.body)) : undefined,
      };
      calls.push(call);
      return respond(call);
    }),
  );
  return calls;
}

// 題 1：Group2(1)、Group1(2)、Group3(3) 送出，預設 Group2；題 2 有 Group1 送出；題 4 沒有任何提交 → 預設無人答對
function ended(decisions?: Partial<DecisionView>[]): View {
  const base: DecisionView[] = [
    { questionNumber: "1", kind: "WINNER", winnerGroup: "Group2", isDefault: true },
    { questionNumber: "2", kind: "WINNER", winnerGroup: "Group1", isDefault: true },
    { questionNumber: "4", kind: "NO_CORRECT", winnerGroup: null, isDefault: true },
  ];
  return {
    role: "teacher",
    phase: "ENDED",
    groups: ["Group1", "Group2", "Group3"],
    board: [
      boardEntry(question("1", ["敘述一"]), [
        submission("Group2", 1, ["乙"]),
        submission("Group1", 2, ["甲"]),
        submission("Group3", 3, ["丙"]),
      ]),
      boardEntry(question("2", ["敘述二"]), [submission("Group1", 1, ["x"])]),
      boardEntry(question("4", ["敘述四"])),
    ],
    decisions: base.map((d, i) => ({ ...d, ...(decisions?.[i] ?? {}) })),
  };
}

const select = (n: string) => screen.getByLabelText(`題 ${n} 判定`);

describe("ResultConfirmationPanel：確認勝出組並公布（US5）", () => {
  beforeEach(() => FakeWebSocket.install());
  afterEach(() => {
    FakeWebSocket.restore();
    vi.unstubAllGlobals();
  });

  it("每題顯示目前判定，預設判定有標示", () => {
    renderTeacher(<ResultConfirmationPanel />, "ENDED", ended([{}, { isDefault: false }, {}]));
    expect(screen.getByTestId("current-1")).toHaveTextContent("Group2（預設）");
    expect(screen.getByTestId("current-2")).toHaveTextContent("Group1");
    expect(screen.getByTestId("current-2")).not.toHaveTextContent("預設");
    expect(screen.getByTestId("current-4")).toHaveTextContent("無人答對（預設）");
  });

  it("選項只有該題有送出的組別與「無人答對」；沒有提交的題只能是無人答對", () => {
    renderTeacher(<ResultConfirmationPanel />, "ENDED", ended());
    const options = (n: string) => within(select(n)).getAllByRole("option").map((o) => o.textContent);
    expect(options("1")).toEqual(["Group2", "Group1", "Group3", "無人答對"]);
    expect(options("2")).toEqual(["Group1", "無人答對"]);
    expect(options("4")).toEqual(["無人答對"]);
  });

  it("改選勝出組：先顯示確認提示（題號、原判定 → 新判定），確認後才送出請求", async () => {
    const calls = mockFetch();
    const user = userEvent.setup();
    renderTeacher(<ResultConfirmationPanel />, "ENDED", ended());

    await user.selectOptions(select("1"), "Group3");
    const dialog = screen.getByRole("dialog");
    expect(dialog).toHaveTextContent("題 1");
    expect(dialog).toHaveTextContent("原判定 Group2（預設）");
    expect(dialog).toHaveTextContent("新判定 Group3");
    expect(calls).toHaveLength(0); // 確認前沒有任何請求

    await user.click(within(dialog).getByRole("button", { name: "確認" }));
    expect(calls).toHaveLength(1);
    expect(calls[0]).toMatchObject({
      url: "/api/results/decisions",
      method: "POST",
      body: { questionNumber: "1", kind: "WINNER", winnerGroup: "Group3" },
    });
    expect(calls[0].headers.Authorization).toBe("Bearer t-token");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("取消不送請求，判定與選單都不變", async () => {
    const calls = mockFetch();
    const user = userEvent.setup();
    renderTeacher(<ResultConfirmationPanel />, "ENDED", ended());
    await user.selectOptions(select("1"), "Group1");
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "取消" }));
    expect(calls).toHaveLength(0);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(select("1")).toHaveValue("Group2");
    expect(screen.getByTestId("current-1")).toHaveTextContent("Group2（預設）");
  });

  it("標記「無人答對」同樣先確認，本體只有題號與 kind", async () => {
    const calls = mockFetch();
    const user = userEvent.setup();
    renderTeacher(<ResultConfirmationPanel />, "ENDED", ended());
    await user.selectOptions(select("2"), "NO_CORRECT");
    const dialog = screen.getByRole("dialog");
    expect(dialog).toHaveTextContent("題 2");
    expect(dialog).toHaveTextContent("原判定 Group1（預設）");
    expect(dialog).toHaveTextContent("新判定 無人答對");
    expect(calls).toHaveLength(0);
    await user.click(within(dialog).getByRole("button", { name: "確認" }));
    expect(calls).toHaveLength(1);
    expect(calls[0].body).toEqual({ questionNumber: "2", kind: "NO_CORRECT" });
  });

  it("選擇與目前相同的判定不跳出提示、不送請求", async () => {
    const calls = mockFetch();
    const user = userEvent.setup();
    renderTeacher(<ResultConfirmationPanel />, "ENDED", ended());
    await user.selectOptions(select("1"), "Group2");
    await user.selectOptions(select("4"), "NO_CORRECT");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(calls).toHaveLength(0);
  });

  it("伺服器更新判定（view_updated）後，畫面與選單跟著更新", () => {
    renderTeacher(<ResultConfirmationPanel />, "ENDED", ended());
    pushView(ended([{ winnerGroup: "Group3", isDefault: false }]));
    expect(screen.getByTestId("current-1")).toHaveTextContent("Group3");
    expect(screen.getByTestId("current-1")).not.toHaveTextContent("預設");
    expect(select("1")).toHaveValue("Group3");
  });

  it("「公布結果」先顯示「公布後不可再改選」確認；取消不送請求", async () => {
    const calls = mockFetch();
    const user = userEvent.setup();
    renderTeacher(<ResultConfirmationPanel />, "ENDED", ended());
    await user.click(screen.getByRole("button", { name: "公布結果" }));
    const dialog = screen.getByRole("dialog");
    expect(dialog).toHaveTextContent("公布後不可再改選");
    expect(calls).toHaveLength(0);
    await user.click(within(dialog).getByRole("button", { name: "取消" }));
    expect(calls).toHaveLength(0);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("確認公布才送出 POST /api/activity/phase/publish-result", async () => {
    const calls = mockFetch(() => json(200, { accepted: true, phase: "RESULT_PUBLISHED" }));
    const user = userEvent.setup();
    renderTeacher(<ResultConfirmationPanel />, "ENDED", ended());
    await user.click(screen.getByRole("button", { name: "公布結果" }));
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "確認" }));
    expect(calls).toHaveLength(1);
    expect(calls[0]).toMatchObject({ url: "/api/activity/phase/publish-result", method: "POST" });
    expect(calls[0].headers.Authorization).toBe("Bearer t-token");
  });

  it("伺服器回 DECISION_LOCKED 時顯示訊息", async () => {
    mockFetch(() =>
      json(409, {
        error: { code: "DECISION_LOCKED", message: "目前階段為「結果已公布」，無法變更判定", phase: "RESULT_PUBLISHED" },
      }),
    );
    const user = userEvent.setup();
    renderTeacher(<ResultConfirmationPanel />, "ENDED", ended());
    await user.selectOptions(select("1"), "Group3");
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "確認" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("目前階段為「結果已公布」，無法變更判定");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("伺服器回 INVALID_TRANSITION（另一個分頁已公布）時顯示訊息", async () => {
    mockFetch(() =>
      json(409, {
        error: {
          code: "INVALID_TRANSITION",
          message: "目前階段為「結果已公布」，無法執行此操作",
          phase: "RESULT_PUBLISHED",
        },
      }),
    );
    const user = userEvent.setup();
    renderTeacher(<ResultConfirmationPanel />, "ENDED", ended());
    await user.click(screen.getByRole("button", { name: "公布結果" }));
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "確認" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("目前階段為「結果已公布」，無法執行此操作");
  });

  it("不是已結束階段時不顯示面板", () => {
    const view: View = { role: "teacher", phase: "ANSWERING", groups: ["Group1"], board: [] };
    renderTeacher(<ResultConfirmationPanel />, "ANSWERING", view);
    expect(screen.queryByRole("button", { name: "公布結果" })).not.toBeInTheDocument();
  });
});
