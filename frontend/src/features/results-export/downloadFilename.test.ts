import { describe, expect, it } from "vitest";
import { DEFAULT_DOWNLOAD_FILENAME, parseDownloadFilename } from "./downloadFilename";

const FULL =
  `attachment; filename="quiz-results_20261125-143005.csv"; ` +
  `filename*=UTF-8''%E6%90%B6%E7%AD%94%E7%B5%90%E6%9E%9C_20261125-143005.csv`;

describe("parseDownloadFilename", () => {
  it("filename* 優先（中文檔名）", () => {
    expect(parseDownloadFilename(FULL)).toBe("搶答結果_20261125-143005.csv");
  });

  it("filename* 在前也一樣優先", () => {
    const reversed =
      `attachment; filename*=UTF-8''%E6%90%B6%E7%AD%94%E7%B5%90%E6%9E%9C_20261125-143005.csv; ` +
      `filename="quiz-results_20261125-143005.csv"`;
    expect(parseDownloadFilename(reversed)).toBe("搶答結果_20261125-143005.csv");
  });

  it("只有 filename 時用英數備援", () => {
    expect(parseDownloadFilename(`attachment; filename="quiz-results_20261125-143005.csv"`)).toBe(
      "quiz-results_20261125-143005.csv",
    );
  });

  it.each([null, "", "attachment", "inline"])("都沒有時用預設檔名（%s）", (header) => {
    expect(parseDownloadFilename(header)).toBe(DEFAULT_DOWNLOAD_FILENAME);
  });

  it("filename* 的百分比編碼損壞時退回 filename", () => {
    const broken = `attachment; filename="quiz-results_x.csv"; filename*=UTF-8''%E6%90%`;
    expect(parseDownloadFilename(broken)).toBe("quiz-results_x.csv");
  });

  it("檔名不可帶路徑分隔字元", () => {
    const evil = `attachment; filename*=UTF-8''..%2F..%2Fevil.csv`;
    const name = parseDownloadFilename(evil);
    expect(name).not.toContain("/");
    expect(name).not.toContain("\\");
  });
});
