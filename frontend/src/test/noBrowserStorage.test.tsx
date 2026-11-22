import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { StudentEntry, TeacherEntry } from "../App";
import { SessionProvider } from "../session/SessionProvider";
import { FakeWebSocket } from "./fakeWebSocket";

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

describe("不使用 Cookie 與瀏覽器儲存（FR-004）", () => {
  const spies: Array<ReturnType<typeof vi.spyOn>> = [];
  const indexedDbOpen = vi.fn();

  beforeEach(() => {
    FakeWebSocket.install();
    spies.push(
      vi.spyOn(Storage.prototype, "setItem"),
      vi.spyOn(Storage.prototype, "getItem"),
      vi.spyOn(Storage.prototype, "removeItem"),
      vi.spyOn(Document.prototype, "cookie", "get"),
      vi.spyOn(Document.prototype, "cookie", "set"),
    );
    Object.defineProperty(globalThis, "indexedDB", {
      value: { open: indexedDbOpen },
      configurable: true,
    });
  });

  afterEach(() => {
    spies.splice(0).forEach((s) => s.mockRestore());
    indexedDbOpen.mockReset();
    Reflect.deleteProperty(globalThis, "indexedDB");
    FakeWebSocket.restore();
    vi.unstubAllGlobals();
  });

  it("老師登入、學生加入、階段更新、被踢回的流程中皆不呼叫儲存 API", async () => {
    // 依路徑回應（老師控制台進入時還會取得匯入狀態，不能依呼叫順序）
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        if (url === "/api/auth/teacher/login")
          return json(200, { sessionToken: "t", role: "teacher", phase: "PREPARING", groups: [] });
        if (url === "/api/students/join")
          return json(200, { sessionToken: "s", role: "student", group: "Group1", phase: "PREPARING" });
        if (url === "/api/questions/import-status")
          return json(200, {
            serviceAccount: { configured: true, email: "a@b.invalid", setupHint: "x" },
            current: null,
            importInProgress: false,
          });
        throw new Error(`未預期的請求：${url}`);
      }),
    );

    // 老師登入
    const teacher = render(
      <SessionProvider>
        <TeacherEntry />
      </SessionProvider>,
    );
    await userEvent.type(screen.getByLabelText("帳號"), "T001");
    await userEvent.type(screen.getByLabelText("密碼"), "T001");
    await userEvent.click(screen.getByRole("button", { name: "登入" }));
    await screen.findByRole("heading", { name: "老師控制台" });
    teacher.unmount();

    // 學生加入
    render(
      <SessionProvider>
        <StudentEntry />
      </SessionProvider>,
    );
    await userEvent.type(screen.getByLabelText("組別代碼"), "Group1");
    await userEvent.click(screen.getByRole("button", { name: "加入" }));
    await screen.findByTestId("student-group");

    // 階段更新
    const ws = FakeWebSocket.last;
    act(() => {
      ws.simulateOpen();
      ws.simulateMessage({ type: "phase_changed", phase: "ANSWERING", changedAt: "2026-11-21T09:30:00Z" });
    });
    expect(screen.getByTestId("phase-badge")).toHaveTextContent("搶答中");

    // 被踢回
    act(() => {
      ws.simulateMessage({ type: "kicked", reason: "GROUP_REMOVED", message: "該組別已被移除" });
      ws.simulateClose(4410);
    });
    expect(screen.getByRole("status")).toHaveTextContent("該組別已被移除");

    for (const spy of spies) expect(spy).not.toHaveBeenCalled();
    expect(indexedDbOpen).not.toHaveBeenCalled();
  });
});

describe("匯入流程不使用 Cookie 與瀏覽器儲存（T040）", () => {
  const spies: Array<ReturnType<typeof vi.spyOn>> = [];
  const indexedDbOpen = vi.fn();
  const summary = {
    title: "學習單",
    questionCount: 1,
    answerCellCount: 1,
    questions: [{ number: "1", answerCells: ["學習單!G5"] }],
    layouts: [{ sheetName: "學習單", headerRow: 4, numberColumn: "B", answerColumn: "G", detectedBy: "HEADER" }],
    importedAt: "2026-11-23T09:30:00Z",
  };

  beforeEach(() => {
    FakeWebSocket.install();
    spies.push(
      vi.spyOn(Storage.prototype, "setItem"),
      vi.spyOn(Storage.prototype, "getItem"),
      vi.spyOn(Storage.prototype, "removeItem"),
      vi.spyOn(Document.prototype, "cookie", "get"),
      vi.spyOn(Document.prototype, "cookie", "set"),
    );
    Object.defineProperty(globalThis, "indexedDB", { value: { open: indexedDbOpen }, configurable: true });
    Object.defineProperty(navigator, "clipboard", {
      value: { writeText: vi.fn().mockResolvedValue(undefined) },
      configurable: true,
    });
  });

  afterEach(() => {
    spies.splice(0).forEach((s) => s.mockRestore());
    indexedDbOpen.mockReset();
    Reflect.deleteProperty(globalThis, "indexedDB");
    Reflect.deleteProperty(navigator, "clipboard");
    FakeWebSocket.restore();
    vi.unstubAllGlobals();
  });

  it("匯入、複製 email、展開辨識細節、收到 questions_updated 皆不呼叫儲存 API", async () => {
    const fetchMock = vi.fn(async (url: string) => {
      if (url === "/api/auth/teacher/login")
        return json(200, { sessionToken: "t", role: "teacher", phase: "PREPARING", groups: [] });
      if (url === "/api/questions/import-status")
        return json(200, {
          serviceAccount: { configured: true, email: "a@b.invalid", setupHint: "請分享" },
          current: null,
          importInProgress: false,
        });
      if (url === "/api/questions/import") return json(200, summary);
      throw new Error(`未預期的請求：${url}`);
    });
    vi.stubGlobal("fetch", fetchMock);

    render(
      <SessionProvider>
        <TeacherEntry />
      </SessionProvider>,
    );
    await userEvent.type(screen.getByLabelText("帳號"), "T001");
    await userEvent.type(screen.getByLabelText("密碼"), "T001");
    await userEvent.click(screen.getByRole("button", { name: "登入" }));
    await screen.findByRole("heading", { name: "老師控制台" });

    await userEvent.click(await screen.findByRole("button", { name: "複製" }));
    await screen.findByText("已複製");
    await userEvent.type(screen.getByLabelText("試算表連結或 ID"), "abc");
    await userEvent.click(screen.getByRole("button", { name: /匯入/ }));
    await screen.findByText("共 1 題、1 個作答格");
    await userEvent.click(screen.getByText("辨識細節"));
    act(() => {
      FakeWebSocket.last.simulateMessage({ type: "questions_updated", summary: { ...summary, title: "新版" } });
    });
    expect(screen.getByRole("heading", { name: "新版" })).toBeInTheDocument();

    expect(fetchMock.mock.calls.some(([url]) => url === "/api/questions/import")).toBe(true);
    for (const spy of spies) expect(spy).not.toHaveBeenCalled();
    expect(indexedDbOpen).not.toHaveBeenCalled();
  });
});

describe("原始碼靜態掃描", () => {
  const srcDir = join(process.cwd(), "src"); // vitest 從 frontend/ 執行

  function sourceFiles(dir: string): string[] {
    return readdirSync(dir).flatMap((name) => {
      const full = join(dir, name);
      if (statSync(full).isDirectory()) return name === "test" ? [] : sourceFiles(full);
      return /\.(ts|tsx)$/.test(name) && !/\.test\./.test(name) ? [full] : [];
    });
  }

  it("正式程式碼不含 localStorage、sessionStorage、document.cookie、indexedDB", () => {
    const files = sourceFiles(srcDir);
    expect(files.length).toBeGreaterThan(5);
    const offenders = files.filter((f) =>
      /localStorage|sessionStorage|document\.cookie|indexedDB/.test(readFileSync(f, "utf-8")),
    );
    expect(offenders).toEqual([]);
  });
});
