import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import type { GroupSummary, ImportSummary, Phase, View } from "../api/types";
import { PhaseSyncClient } from "../sync/PhaseSyncClient";

export interface TeacherLoginResponse {
  sessionToken: string;
  role: "teacher";
  phase: Phase;
  groups: GroupSummary[];
}

export interface StudentJoinResponse {
  sessionToken: string;
  role: "student";
  group: string;
  phase: Phase;
}

/** 身分只存在 React 記憶體，不使用 Cookie 或任何瀏覽器儲存（FR-004）。 */
interface SessionState {
  role: "teacher" | "student" | null;
  token: string | null;
  group: string | null;
  phase: Phase | null;
  groups: GroupSummary[];
  /** 目前題庫摘要（老師專用；學生永遠是 null） */
  questions: ImportSummary | null;
  /** 伺服器依角色與階段投影的 view（子功能 3＋4）；尚未收到（或舊伺服器沒有 view）時是 null。 */
  view: View | null;
  notice: string | null;
}

const EMPTY: SessionState = {
  role: null,
  token: null,
  group: null,
  phase: null,
  groups: [],
  questions: null,
  view: null,
  notice: null,
};

export const INVALID_NOTICE = "連線已失效，請重新登入或加入";
export const REPLACED_NOTICE = "此分頁連線已被取代";

interface SessionContextValue extends SessionState {
  startTeacherSession: (res: TeacherLoginResponse) => void;
  startStudentSession: (res: StudentJoinResponse) => void;
  clearSession: (notice?: string) => void;
  /** 匯入畫面進入時以 import-status 的 current 初始化；之後由 questions_updated 更新。 */
  setQuestions: (summary: ImportSummary | null) => void;
  /** 以伺服器回應中的 view 立即更新（例如送出答案成功）；內容仍然來自伺服器。 */
  setView: (view: View | null) => void;
}

const SessionContext = createContext<SessionContextValue | null>(null);

export function SessionProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<SessionState>(EMPTY);
  const clientRef = useRef<PhaseSyncClient | null>(null);

  const stopClient = useCallback(() => {
    clientRef.current?.close();
    clientRef.current = null;
  }, []);

  const clearSession = useCallback(
    (notice?: string) => {
      stopClient();
      setState({ ...EMPTY, notice: notice ?? null });
    },
    [stopClient],
  );

  const startClient = useCallback(
    (token: string) => {
      stopClient();
      const client = new PhaseSyncClient({
        onSnapshot: (msg) =>
          setState((s) =>
            msg.role === "teacher"
              ? { ...s, phase: msg.phase, groups: msg.groups, view: msg.view ?? null }
              : { ...s, phase: msg.phase, group: msg.group, view: msg.view ?? null },
          ),
        onPhaseChanged: (phase) => setState((s) => ({ ...s, phase })),
        onViewUpdated: (view) => setState((s) => ({ ...s, view })),
        onGroupsUpdated: (groups) => setState((s) => ({ ...s, groups })),
        onQuestionsUpdated: (summary) =>
          setState((s) => (s.role === "teacher" ? { ...s, questions: summary } : s)),
        onSessionInvalid: () => clearSession(INVALID_NOTICE),
        onReplaced: () => clearSession(REPLACED_NOTICE),
        onKicked: (message) => clearSession(message),
      });
      clientRef.current = client;
      client.connect(token);
    },
    [clearSession, stopClient],
  );

  const startTeacherSession = useCallback(
    (res: TeacherLoginResponse) => {
      setState({
        role: "teacher",
        token: res.sessionToken,
        group: null,
        phase: res.phase,
        groups: res.groups,
        questions: null,
        view: null,
        notice: null,
      });
      startClient(res.sessionToken);
    },
    [startClient],
  );

  const startStudentSession = useCallback(
    (res: StudentJoinResponse) => {
      setState({
        role: "student",
        token: res.sessionToken,
        group: res.group,
        phase: res.phase,
        groups: [],
        questions: null,
        view: null,
        notice: null,
      });
      startClient(res.sessionToken);
    },
    [startClient],
  );

  const setQuestions = useCallback(
    (summary: ImportSummary | null) => setState((s) => ({ ...s, questions: summary })),
    [],
  );

  const setView = useCallback((view: View | null) => setState((s) => ({ ...s, view })), []);

  useEffect(() => stopClient, [stopClient]);

  const value = useMemo(
    () => ({
      ...state,
      startTeacherSession,
      startStudentSession,
      clearSession,
      setQuestions,
      setView,
    }),
    [state, startTeacherSession, startStudentSession, clearSession, setQuestions, setView],
  );
  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession(): SessionContextValue {
  const ctx = useContext(SessionContext);
  if (!ctx) throw new Error("useSession 必須在 SessionProvider 內使用");
  return ctx;
}
