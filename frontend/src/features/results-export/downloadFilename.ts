export const DEFAULT_DOWNLOAD_FILENAME = "quiz-results.csv";

/** 去掉路徑分隔字元，避免伺服器給的檔名帶出目錄。 */
function sanitize(name: string): string {
  const cleaned = name.replace(/[\\/]/g, "_").replace(/[\u0000-\u001f]/g, "").trim();
  return cleaned || DEFAULT_DOWNLOAD_FILENAME;
}

/**
 * 解析 Content-Disposition 的檔名：`filename*`（RFC 5987，UTF-8 百分比編碼）優先，
 * 其次 `filename`（英數備援），都沒有時用預設檔名。
 */
export function parseDownloadFilename(header: string | null | undefined): string {
  if (!header) return DEFAULT_DOWNLOAD_FILENAME;

  const star = /filename\*\s*=\s*UTF-8''([^;]+)/i.exec(header);
  if (star) {
    try {
      return sanitize(decodeURIComponent(star[1].trim()));
    } catch {
      /* 編碼損壞：退回 filename */
    }
  }

  const plain = /filename\s*=\s*(?:"([^"]*)"|([^;]+))/i.exec(header);
  if (plain) return sanitize((plain[1] ?? plain[2] ?? "").trim());

  return DEFAULT_DOWNLOAD_FILENAME;
}
