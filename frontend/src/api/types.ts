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

/** 子功能 3＋4：伺服器以 ViewProjector 依「角色 × 階段」產生的 view（contracts/view-projection.md）。 */
export interface QuestionCellView {
  /** 題內順序，1 起算 */
  index: number;
  /** 純文字，可為 ""；換行以 \n 表示 */
  description: string;
  descriptionTruncated: boolean;
}

export interface QuestionView {
  number: string;
  cellCount: number;
  cells: QuestionCellView[];
}

/** 本組已送出的題目（沒有 rank、receivedSeq、submittedBy）。 */
export interface OwnSubmissionView {
  questionNumber: string;
  answers: string[];
}

export interface SubmissionView {
  group: string;
  rank: number;
  answers: string[];
}

export type DecisionKind = "WINNER" | "NO_CORRECT";

export interface DecisionView {
  questionNumber: string;
  kind: DecisionKind;
  winnerGroup: string | null;
  isDefault: boolean;
}

export interface ResultView {
  question: QuestionView;
  decision: { kind: DecisionKind; winnerGroup: string | null };
  submissions: SubmissionView[];
}

export interface BoardEntry {
  question: QuestionView;
  submissions: SubmissionView[];
}

export type StudentView =
  | { role: "student"; phase: "PREPARING"; group: string }
  | {
      role: "student";
      phase: "ANSWERING";
      group: string;
      questions: QuestionView[];
      ownSubmissions: OwnSubmissionView[];
    }
  | { role: "student"; phase: "ENDED"; group: string; awaitingConfirmation: true }
  | { role: "student"; phase: "RESULT_PUBLISHED"; group: string; results: ResultView[] };

/** 子功能 5：寫回結果（contracts/http-api.md 的 WritebackResult）。 */
export type WritebackStatus = "SUCCEEDED" | "FAILED" | "INTERRUPTED";

export interface LayoutMismatchView {
  questionNumber: string;
  reason: string;
}

export interface WritebackResult {
  finishedAt: string;
  status: WritebackStatus;
  questionCount: number;
  cellCount: number;
  /** 工作表!儲存格 */
  writtenCells: string[];
  unwrittenCells: string[];
  errorCode: string | null;
  message: string | null;
  /** 只在 EDIT_PERMISSION_REQUIRED、NO_ACCESS 時有值 */
  serviceAccountEmail: string | null;
  mismatches: LayoutMismatchView[];
}

export interface WritebackPlanCell {
  questionNumber: string;
  cellIndex: number;
  location: string;
  answer: string;
  currentText: string | null;
}

export interface WritebackPlan {
  spreadsheetTitle: string;
  questionCount: number;
  cellCount: number;
  overwriteCount: number;
  lastWrittenAt: string | null;
  cells: WritebackPlanCell[];
  skippedQuestions: string[];
  readError: { code: string; message: string } | null;
}

/**
 * 老師 view 的 export 區塊：只在「結果已公布」且有匯出或寫回紀錄（或寫回進行中）時才存在。
 * 缺少視為預設值（csvExportedAt = null、writeback = { inProgress: false, last: null }）。
 */
export interface ExportBlock {
  csvExportedAt: string | null;
  writeback: { inProgress: boolean; last: WritebackResult | null };
}

export type TeacherView =
  | { role: "teacher"; phase: "PREPARING" }
  | { role: "teacher"; phase: "ANSWERING"; groups: string[]; board: BoardEntry[] }
  | {
      role: "teacher";
      phase: "ENDED";
      groups: string[];
      board: BoardEntry[];
      decisions: DecisionView[];
    }
  | {
      role: "teacher";
      phase: "RESULT_PUBLISHED";
      groups: string[];
      board: BoardEntry[];
      results: ResultView[];
      export?: ExportBlock;
    };

export type View = StudentView | TeacherView;

export interface ApiErrorBody {
  error: { code: string; message: string; [extra: string]: unknown };
}

export type ServerMessage =
  // view 是子功能 3＋4 新增；舊伺服器沒有 view 時視為 null（只顯示階段）
  | { type: "snapshot"; role: "teacher"; phase: Phase; groups: GroupSummary[]; view?: View }
  | { type: "snapshot"; role: "student"; phase: Phase; group: string; view?: View }
  | { type: "view_updated"; view: View }
  | { type: "phase_changed"; phase: Phase; changedAt: string }
  | { type: "groups_updated"; groups: GroupSummary[] }
  // summary 為 null：老師重新開始，題庫已清空（由 005 修訂子功能 2 契約）
  | { type: "questions_updated"; summary: ImportSummary | null }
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
