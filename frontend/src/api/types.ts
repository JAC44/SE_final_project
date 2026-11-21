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

export interface ApiErrorBody {
  error: { code: string; message: string; [extra: string]: unknown };
}

export type ServerMessage =
  | { type: "snapshot"; role: "teacher"; phase: Phase; groups: GroupSummary[] }
  | { type: "snapshot"; role: "student"; phase: Phase; group: string }
  | { type: "phase_changed"; phase: Phase; changedAt: string }
  | { type: "groups_updated"; groups: GroupSummary[] }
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
