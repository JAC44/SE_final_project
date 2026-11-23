export type Phase = "PREPARING" | "ANSWERING" | "ENDED" | "RESULT_PUBLISHED";

export const PHASE_LABELS: Record<Phase, string> = {
  PREPARING: "準備中",
  ANSWERING: "搶答中",
  ENDED: "已結束",
  RESULT_PUBLISHED: "結果已公布",
};

export interface GroupSummary {
  code: string;
  memberCount: number;
}

/** 子功能 2：匯入結果（只給老師；不含試算表 ID、題目敘述或憑證資訊）。 */
export interface LayoutSummary {
  sheetName: string;
  /** 1 起算；備援辨識時為 null */
  headerRow: number | null;
  numberColumn: string;
  answerColumn: string;
  /** 欄字母；沒有敘述欄（含備援辨識）為 null；舊版資料沒有此欄位（003） */
  descriptionColumn?: string | null;
  detectedBy: "HEADER" | "FALLBACK";
}

/** 作答格的題目敘述（003）：純文字，只能以文字節點顯示。 */
export interface AnswerCellSummary {
  /** 工作表!儲存格，與 answerCells 同位置的值相同 */
  cell: string;
  /** 可為 ""；換行以 \n 表示；最多 500 字 */
  description: string;
  /** 原文超過 500 字被截斷 */
  descriptionTruncated: boolean;
}

export interface QuestionSummary {
  number: string;
  /** 工作表!儲存格，例如「學習單!G5」 */
  answerCells: string[];
  /** 長度與順序同 answerCells；舊版資料沒有此欄位，視同沒有敘述（003） */
  answerCellDetails?: AnswerCellSummary[];
}

export interface ImportSummary {
  title: string;
  questionCount: number;
  answerCellCount: number;
  questions: QuestionSummary[];
  layouts: LayoutSummary[];
  importedAt: string;
}

export interface ServiceAccountInfo {
  configured: boolean;
  email: string | null;
  setupHint: string;
}

export interface ImportStatus {
  serviceAccount: ServiceAccountInfo;
  current: ImportSummary | null;
  importInProgress: boolean;
}

export interface ApiErrorBody {
  error: { code: string; message: string; [extra: string]: unknown };
}

export type ServerMessage =
  | { type: "snapshot"; role: "teacher"; phase: Phase; groups: GroupSummary[] }
  | { type: "snapshot"; role: "student"; phase: Phase; group: string }
  | { type: "phase_changed"; phase: Phase; changedAt: string }
  | { type: "groups_updated"; groups: GroupSummary[] }
  | { type: "questions_updated"; summary: ImportSummary }
  | {
      type: "kicked";
      reason: "GROUP_REMOVED" | "GROUP_RENAMED";
      newCode?: string;
      message: string;
    }
  | { type: "pong" };

export const CLOSE_UNAUTHENTICATED = 4401;
export const CLOSE_REPLACED = 4409;
export const CLOSE_KICKED = 4410;
