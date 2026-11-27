import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Phase } from "../../api/types";
import { FakeWebSocket } from "../../test/fakeWebSocket";
import { jsonResponse } from "../../test/exportFixtures";
import { renderWithSession } from "../../test/renderWithSession";
import { ExportCsvButton } from "./ExportCsvButton";

const CSV_HEADERS = {
  "Content-Type": "text/csv; charset=utf-8",
  "Content-Disposition":
    `attachment; filename="quiz-results_20261125-143005.csv"; ` +
    `filename*=UTF-8''%E6%90%B6%E7%AD%94%E7%B5%90%E6%9E%9C_20261125-143005.csv`,
};

const button = () => screen.findByRole("button", { name: "匯出 CSV" });

describe("ExportCsvButton", () => {
  let clicked: Array<{ download: string; href: string }>;

  beforeEach(() => {
    FakeWebSocket.install();
    clicked = [];
    vi.stubGlobal("URL", Object.assign(URL, {
      createObjectURL: vi.fn(() => "blob:fake-csv"),
      revokeObjectURL: vi.fn(),
    }));
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) {
      clicked.push({ download: this.download, href: this.href });
    });
  });
  afterEach(() => {
    FakeWebSocket.restore();
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it.each<[Phase, boolean]>([
    ["PREPARING", false],
    ["ANSWERING", false],
    ["ENDED", false],
    ["RESULT_PUBLISHED", true],
  ])("%s 時可按=%s", async (phase, enabled) => {
    renderWithSession(<ExportCsvButton />, { role: "teacher", phase });
    await vi.waitFor(async () => expect((await button()).hasAttribute("disabled")).toBe(!enabled));
  });

  it("以 fetch 帶 Authorization: Bearer 取得、轉 Blob、以暫時 <a download> 觸發，檔名為中文檔名", async () => {
    const fetchMock = vi.fn(async () => new Response("題號,組別\r\n", { status: 200, headers: CSV_HEADERS }));
    vi.stubGlobal("fetch", fetchMock);
    renderWithSession(<ExportCsvButton />, { role: "teacher", phase: "RESULT_PUBLISHED" });
    const btn = await button();
    await vi.waitFor(() => expect(btn).toBeEnabled());
    await userEvent.click(btn);

    await vi.waitFor(() => expect(clicked).toHaveLength(1));
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit & { headers: Record<string, string> }];
    expect(url).toBe("/api/results/export.csv");
    expect(init.headers.Authorization).toBe("Bearer t-token");
    expect(init.credentials).toBe("omit");
    expect(clicked[0].download).toBe("搶答結果_20261125-143005.csv");
    expect(clicked[0].href).toBe("blob:fake-csv");
    const blobArg = (URL.createObjectURL as ReturnType<typeof vi.fn>).mock.calls[0][0];
    expect(blobArg).toBeInstanceOf(Blob);
    // 暫時的連結用完即移除，並釋放 Blob 網址
    expect(document.querySelector("a[download]")).toBeNull();
    expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:fake-csv");
  });

  it("token 不出現在網址（沒有 query string、沒有 token 字樣），也不把 token 放進 <a href>", async () => {
    const fetchMock = vi.fn(async () => new Response("x", { status: 200, headers: CSV_HEADERS }));
    vi.stubGlobal("fetch", fetchMock);
    renderWithSession(<ExportCsvButton />, { role: "teacher", phase: "RESULT_PUBLISHED" });
    const btn = await button();
    await vi.waitFor(() => expect(btn).toBeEnabled());
    await userEvent.click(btn);
    await vi.waitFor(() => expect(clicked).toHaveLength(1));

    const [url] = fetchMock.mock.calls[0] as unknown as [string];
    expect(url).not.toContain("?");
    expect(url).not.toContain("t-token");
    expect(url.toLowerCase()).not.toContain("token");
    expect(clicked[0].href).not.toContain("t-token");
    expect(document.body.innerHTML).not.toContain("t-token");
  });

  it("伺服器回 409 時顯示訊息、不觸發下載", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        jsonResponse(409, { error: { code: "RESULT_NOT_PUBLISHED", message: "結果公布後才能匯出或寫回" } }),
      ),
    );
    renderWithSession(<ExportCsvButton />, { role: "teacher", phase: "RESULT_PUBLISHED" });
    const btn = await button();
    await vi.waitFor(() => expect(btn).toBeEnabled());
    await userEvent.click(btn);
    expect(await screen.findByRole("alert")).toHaveTextContent("結果公布後才能匯出或寫回");
    expect(clicked).toHaveLength(0);
  });

  it("不寫入 localStorage、sessionStorage 或 Cookie", async () => {
    const setItem = vi.spyOn(Storage.prototype, "setItem");
    vi.stubGlobal("fetch", vi.fn(async () => new Response("x", { status: 200, headers: CSV_HEADERS })));
    renderWithSession(<ExportCsvButton />, { role: "teacher", phase: "RESULT_PUBLISHED" });
    const btn = await button();
    await vi.waitFor(() => expect(btn).toBeEnabled());
    await userEvent.click(btn);
    await vi.waitFor(() => expect(clicked).toHaveLength(1));
    expect(setItem).not.toHaveBeenCalled();
    expect(document.cookie).toBe("");
  });
});
