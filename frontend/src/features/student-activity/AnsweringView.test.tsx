import { act, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { View } from "../../api/types";
import { FakeWebSocket } from "../../test/fakeWebSocket";
import { pushView, question, renderStudent, studentAnswering } from "../../test/viewHelpers";
import { AnsweringView } from "./AnsweringView";

const FAMILY = "\u{1F468}‍\u{1F469}‍\u{1F467}‍\u{1F466}";

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

interface Call {
  url: string;
  method: string;
  headers: Record<string, string>;
  body: unknown;
}

/** 回應 POST /api/answers，並記錄每次請求。 */
function mockAnswers(respond: (call: Call) => Response) {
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

const TWO_CELLS = studentAnswering("Group1", [question("1", ["敘述一", "敘述二"]), question("2", ["敘述三"])]);

const cell = (n: string, i: number) => screen.getByLabelText(`題 ${n} 第 ${i} 格`);

describe("AnsweringView：整題送出（US2）", () => {
  beforeEach(() => FakeWebSocket.install());
  afterEach(() => {
    FakeWebSocket.restore();
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it("題 1 兩格都填才送出，整題一次送出一個請求", async () => {
    const calls = mockAnswers(() => json(200, { accepted: true, view: TWO_CELLS }));
    const user = userEvent.setup();
    renderStudent(<AnsweringView />, "Group1", "ANSWERING", TWO_CELLS);

    await user.type(cell("1", 1), "答案甲");
    await user.type(cell("1", 2), "答案乙");
    await user.click(screen.getByRole("button", { name: "送出題 1" }));

    expect(calls).toHaveLength(1);
    expect(calls[0].url).toBe("/api/answers");
    expect(calls[0].method).toBe("POST");
    expect(calls[0].headers.Authorization).toBe("Bearer s-token");
    expect(calls[0].body).toEqual({ questionNumber: "1", answers: ["答案甲", "答案乙"] });
  });

  it("三格的題也是一次送出，答案依格序排列", async () => {
    const view = studentAnswering("Group1", [question("7", ["a", "b", "c"])]);
    const calls = mockAnswers(() => json(200, { accepted: true, view }));
    const user = userEvent.setup();
    renderStudent(<AnsweringView />, "Group1", "ANSWERING", view);
    await user.type(cell("7", 3), "丙");
    await user.type(cell("7", 1), "甲");
    await user.type(cell("7", 2), "乙");
    await user.click(screen.getByRole("button", { name: "送出題 7" }));
    expect(calls).toHaveLength(1);
    expect(calls[0].body).toEqual({ questionNumber: "7", answers: ["甲", "乙", "丙"] });
  });

  it("有空白格時不送出，並標示是哪幾格未填", async () => {
    const calls = mockAnswers(() => json(200, { accepted: true, view: TWO_CELLS }));
    const user = userEvent.setup();
    renderStudent(<AnsweringView />, "Group1", "ANSWERING", TWO_CELLS);

    await user.type(cell("1", 1), "只填第一格");
    await user.click(screen.getByRole("button", { name: "送出題 1" }));

    expect(calls).toHaveLength(0);
    expect(within(screen.getByTestId("question-1")).getByRole("alert")).toHaveTextContent("第 2 格尚未填寫");
    expect(cell("1", 2)).toHaveAttribute("aria-invalid", "true");
    expect(cell("1", 1)).not.toHaveAttribute("aria-invalid", "true");
  });

  it("只有空白字元也算未填；多格未填以「、」串接", async () => {
    const calls = mockAnswers(() => json(200, { accepted: true, view: TWO_CELLS }));
    const user = userEvent.setup();
    renderStudent(<AnsweringView />, "Group1", "ANSWERING", TWO_CELLS);
    await user.type(cell("1", 1), "   ");
    await user.click(screen.getByRole("button", { name: "送出題 1" }));
    expect(calls).toHaveLength(0);
    expect(screen.getByRole("alert")).toHaveTextContent("第 1、2 格尚未填寫");
  });

  it("字數提示「n／200」以字素群計算：家庭表情是 1／200", async () => {
    const user = userEvent.setup();
    renderStudent(<AnsweringView />, "Group1", "ANSWERING", TWO_CELLS);
    expect(screen.getByTestId("count-1-1")).toHaveTextContent("0／200");
    await user.click(cell("1", 1));
    await user.paste(FAMILY);
    expect(screen.getByTestId("count-1-1")).toHaveTextContent("1／200");
    await user.click(cell("1", 2));
    await user.paste("中文，答案。");
    expect(screen.getByTestId("count-1-2")).toHaveTextContent("6／200");
  });

  it("200 個家庭表情剛好 200 字，可以送出；201 個中文字顯示超過提示並停用送出", async () => {
    const view = studentAnswering("Group1", [question("1", ["x"])]);
    mockAnswers(() => json(200, { accepted: true, view }));
    const user = userEvent.setup();
    renderStudent(<AnsweringView />, "Group1", "ANSWERING", view);

    await user.click(cell("1", 1));
    await user.paste(FAMILY.repeat(200));
    expect(screen.getByTestId("count-1-1")).toHaveTextContent("200／200");
    expect(screen.queryByText(/超過 200 字/)).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "送出題 1" })).toBeEnabled();

    await user.clear(cell("1", 1));
    await user.click(cell("1", 1));
    await user.paste("中".repeat(201));
    expect(screen.getByTestId("count-1-1")).toHaveTextContent("201／200");
    expect(screen.getByText(/超過 200 字/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "送出題 1" })).toBeDisabled();
  });

  it("前後空白不算字數（與伺服器去除空白後計算一致）", async () => {
    const user = userEvent.setup();
    renderStudent(<AnsweringView />, "Group1", "ANSWERING", TWO_CELLS);
    await user.click(cell("1", 1));
    await user.paste(`  ${"中".repeat(200)}　`);
    expect(screen.getByTestId("count-1-1")).toHaveTextContent("200／200");
    expect(screen.getByRole("button", { name: "送出題 1" })).toBeEnabled();
  });

  it("伺服器回 ANSWER_TOO_LONG 時指出是哪一格", async () => {
    mockAnswers(() =>
      json(422, { error: { code: "ANSWER_TOO_LONG", message: "第 2 格超過 200 字", tooLongCells: [2] } }),
    );
    const user = userEvent.setup();
    renderStudent(<AnsweringView />, "Group1", "ANSWERING", TWO_CELLS);
    await user.type(cell("1", 1), "甲");
    await user.type(cell("1", 2), "乙");
    await user.click(screen.getByRole("button", { name: "送出題 1" }));

    expect(await screen.findByText("第 2 格超過 200 字")).toBeInTheDocument();
    expect(cell("1", 2)).toHaveAttribute("aria-invalid", "true");
    expect(cell("1", 1)).not.toHaveAttribute("aria-invalid", "true");
    expect(cell("1", 1)).toHaveValue("甲"); // 草稿保留，可以修改後再送
  });

  it("伺服器回 INCOMPLETE_ANSWER 時標出空白格與過長格", async () => {
    mockAnswers(() =>
      json(422, {
        error: { code: "INCOMPLETE_ANSWER", message: "第 1 格尚未填寫", emptyCells: [1], tooLongCells: [2] },
      }),
    );
    const user = userEvent.setup();
    renderStudent(<AnsweringView />, "Group1", "ANSWERING", TWO_CELLS);
    await user.type(cell("1", 1), "甲");
    await user.type(cell("1", 2), "乙");
    await user.click(screen.getByRole("button", { name: "送出題 1" }));
    expect(await screen.findByText("第 1 格尚未填寫")).toBeInTheDocument();
    expect(cell("1", 1)).toHaveAttribute("aria-invalid", "true");
    expect(cell("1", 2)).toHaveAttribute("aria-invalid", "true");
  });

  it("伺服器回 ALREADY_SUBMITTED 時顯示訊息", async () => {
    mockAnswers(() =>
      json(409, { error: { code: "ALREADY_SUBMITTED", message: "本組已送出此題，不可修改" } }),
    );
    const user = userEvent.setup();
    renderStudent(<AnsweringView />, "Group1", "ANSWERING", TWO_CELLS);
    await user.type(cell("1", 1), "甲");
    await user.type(cell("1", 2), "乙");
    await user.click(screen.getByRole("button", { name: "送出題 1" }));
    expect(await screen.findByText("本組已送出此題，不可修改")).toBeInTheDocument();
  });

  it("view 含 ownSubmissions 後該題顯示「本組已送出」，答案以純文字顯示且不可編輯", () => {
    const own = [{ questionNumber: "1", answers: ["<b>粗</b> 👨‍👩‍👧‍👦", "第二行\n**x**"] }];
    renderStudent(<AnsweringView />, "Group1", "ANSWERING", studentAnswering("Group1", [
      question("1", ["敘述一", "敘述二"]),
      question("2", ["敘述三"]),
    ], own));

    const q1 = screen.getByTestId("question-1");
    expect(within(q1).getByText("本組已送出")).toBeInTheDocument();
    expect(screen.getByTestId("own-answer-1-1").textContent).toBe("<b>粗</b> 👨‍👩‍👧‍👦");
    expect(screen.getByTestId("own-answer-1-2").textContent).toBe("第二行\n**x**");
    expect(q1.querySelector("b")).toBeNull();
    expect(screen.queryByLabelText("題 1 第 1 格")).not.toBeInTheDocument();
    expect(within(q1).queryByRole("button", { name: /送出題/ })).not.toBeInTheDocument();
    // 未送出的題仍可作答
    expect(screen.getByLabelText("題 2 第 1 格")).toBeInTheDocument();
    expect(within(screen.getByTestId("question-2")).queryByText("本組已送出")).not.toBeInTheDocument();
  });

  it("送出成功時以回應的 view 立即更新（不必等 WebSocket）", async () => {
    const after = studentAnswering(
      "Group1",
      [question("1", ["敘述一", "敘述二"]), question("2", ["敘述三"])],
      [{ questionNumber: "1", answers: ["甲", "乙"] }],
    );
    mockAnswers(() => json(200, { accepted: true, view: after }));
    const user = userEvent.setup();
    renderStudent(<AnsweringView />, "Group1", "ANSWERING", TWO_CELLS);
    await user.type(cell("1", 1), "甲");
    await user.type(cell("1", 2), "乙");
    await user.click(screen.getByRole("button", { name: "送出題 1" }));
    expect(await within(screen.getByTestId("question-1")).findByText("本組已送出")).toBeInTheDocument();
    expect(screen.getByTestId("own-answer-1-1")).toHaveTextContent("甲");
  });

  it("同組另一人送出題 1（view_updated）時，本機正在填的題 2 草稿不被清掉", async () => {
    const user = userEvent.setup();
    renderStudent(<AnsweringView />, "Group1", "ANSWERING", TWO_CELLS);
    await user.type(cell("2", 1), "還沒送出的草稿");
    pushView(
      studentAnswering(
        "Group1",
        [question("1", ["敘述一", "敘述二"]), question("2", ["敘述三"])],
        [{ questionNumber: "1", answers: ["甲", "乙"] }],
      ),
    );
    expect(cell("2", 1)).toHaveValue("還沒送出的草稿");
    expect(within(screen.getByTestId("question-1")).getByText("本組已送出")).toBeInTheDocument();
  });

  it("草稿只存在元件狀態：不寫入 localStorage、sessionStorage 或 Cookie", async () => {
    const setItem = vi.spyOn(Storage.prototype, "setItem");
    const cookieSet = vi.spyOn(Document.prototype, "cookie", "set");
    const user = userEvent.setup();
    renderStudent(<AnsweringView />, "Group1", "ANSWERING", TWO_CELLS);
    await user.type(cell("1", 1), "草稿");
    await user.type(cell("2", 1), "另一份草稿");
    expect(setItem).not.toHaveBeenCalled();
    expect(cookieSet).not.toHaveBeenCalled();
  });

  it("不是搶答中的 view 時不顯示作答表單", () => {
    const view: View = { role: "student", phase: "ENDED", group: "Group1", awaitingConfirmation: true };
    renderStudent(<AnsweringView />, "Group1", "ENDED", view);
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
  });

  it("送出中按鈕停用，避免重複送出", async () => {
    let release: (r: Response) => void = () => undefined;
    vi.stubGlobal(
      "fetch",
      vi.fn(() => new Promise<Response>((resolve) => (release = resolve))),
    );
    const user = userEvent.setup();
    renderStudent(<AnsweringView />, "Group1", "ANSWERING", TWO_CELLS);
    await user.type(cell("1", 1), "甲");
    await user.type(cell("1", 2), "乙");
    await user.click(screen.getByRole("button", { name: "送出題 1" }));
    expect(screen.getByRole("button", { name: "送出題 1" })).toBeDisabled();
    await act(async () => release(json(200, { accepted: true, view: TWO_CELLS })));
    expect(screen.getByRole("button", { name: "送出題 1" })).toBeEnabled();
  });
});
