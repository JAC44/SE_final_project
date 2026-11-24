import { act } from "@testing-library/react";
import type { ReactElement } from "react";
import type {
  BoardEntry,
  Phase,
  QuestionView,
  ResultView,
  SubmissionView,
  View,
} from "../api/types";
import { FakeWebSocket } from "./fakeWebSocket";
import { renderWithSession } from "./renderWithSession";

/** 一題：每個敘述一格（index 從 1 起）。 */
export function question(number: string, descriptions: string[], truncated = false): QuestionView {
  return {
    number,
    cellCount: descriptions.length,
    cells: descriptions.map((description, i) => ({
      index: i + 1,
      description,
      descriptionTruncated: truncated,
    })),
  };
}

export function submission(group: string, rank: number, answers: string[]): SubmissionView {
  return { group, rank, answers };
}

export function boardEntry(q: QuestionView, submissions: SubmissionView[] = []): BoardEntry {
  return { question: q, submissions };
}

export function resultView(
  q: QuestionView,
  decision: ResultView["decision"],
  submissions: SubmissionView[] = [],
): ResultView {
  return { question: q, decision, submissions };
}

export function studentAnswering(
  group: string,
  questions: QuestionView[],
  ownSubmissions: Array<{ questionNumber: string; answers: string[] }> = [],
): View {
  return { role: "student", phase: "ANSWERING", group, questions, ownSubmissions };
}

/** 模擬伺服器推送的 view_updated；測試中的畫面只會由這個來源取得題目與作答資料。 */
export function pushView(view: View) {
  act(() => {
    FakeWebSocket.last.simulateOpen();
    FakeWebSocket.last.simulateMessage({ type: "view_updated", view });
  });
}

export function pushPhase(phase: Phase) {
  act(() => {
    FakeWebSocket.last.simulateOpen();
    FakeWebSocket.last.simulateMessage({
      type: "phase_changed",
      phase,
      changedAt: "2026-11-24T09:00:00Z",
    });
  });
}

/** 學生分頁：以 snapshot 帶著 view 開始（與伺服器重連時的第一則訊息相同）。 */
export function renderStudent(ui: ReactElement, group: string, phase: Phase, view?: View) {
  const result = renderWithSession(ui, { role: "student", group, phase });
  if (view) {
    act(() => {
      FakeWebSocket.last.simulateOpen();
      FakeWebSocket.last.simulateMessage({ type: "snapshot", role: "student", phase, group, view });
    });
  }
  return result;
}

export function renderTeacher(ui: ReactElement, phase: Phase, view?: View) {
  const result = renderWithSession(ui, { role: "teacher", phase, groups: [] });
  if (view) {
    act(() => {
      FakeWebSocket.last.simulateOpen();
      FakeWebSocket.last.simulateMessage({ type: "snapshot", role: "teacher", phase, groups: [], view });
    });
  }
  return result;
}
