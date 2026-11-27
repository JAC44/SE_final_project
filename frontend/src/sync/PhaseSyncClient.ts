import {
  CLOSE_KICKED,
  CLOSE_REPLACED,
  CLOSE_UNAUTHENTICATED,
  type GroupSummary,
  type ImportSummary,
  type Phase,
  type ServerMessage,
  type View,
} from "../api/types";

export interface SyncHandlers {
  onSnapshot?: (msg: Extract<ServerMessage, { type: "snapshot" }>) => void;
  onPhaseChanged?: (phase: Phase, changedAt: string) => void;
  onGroupsUpdated?: (groups: GroupSummary[]) => void;
  /** summary 為 null 代表題庫已清空（重新開始）。 */
  onQuestionsUpdated?: (summary: ImportSummary | null) => void;
  /** 子功能 3＋4：伺服器推送的完整 view，直接取代目前的 view。 */
  onViewUpdated?: (view: View) => void;
  onSessionInvalid?: () => void;
  onReplaced?: () => void;
  onKicked?: (message: string) => void;
}

export interface SyncOptions {
  pingIntervalMs?: number;
  retryDelaysMs?: number[];
  graceMs?: number;
  url?: string;
}

export const KICKED_FALLBACK_MESSAGE = "所屬組別已變更，請重新加入";

function defaultUrl(): string {
  const scheme = location.protocol === "https:" ? "wss" : "ws";
  return `${scheme}://${location.host}/ws`;
}

/** 階段同步用戶端：WS 連線、auth、重連、訊息分派。 */
export class PhaseSyncClient {
  private ws: WebSocket | null = null;
  private token: string | null = null;
  private closedByUser = false;
  private pingTimer: ReturnType<typeof setInterval> | null = null;
  private retryTimer: ReturnType<typeof setTimeout> | null = null;
  private failedSince: number | null = null;
  private attempt = 0;
  private kickedNotified = false;

  private readonly pingIntervalMs: number;
  private readonly retryDelaysMs: number[];
  private readonly graceMs: number;
  private readonly url: string | undefined;

  constructor(
    private handlers: SyncHandlers,
    opts: SyncOptions = {},
  ) {
    this.pingIntervalMs = opts.pingIntervalMs ?? 20_000;
    this.retryDelaysMs = opts.retryDelaysMs ?? [1000, 2000, 4000];
    this.graceMs = opts.graceMs ?? 10_000;
    this.url = opts.url;
  }

  connect(token: string): void {
    this.token = token;
    this.closedByUser = false;
    this.open();
  }

  close(): void {
    this.closedByUser = true;
    this.cleanupTimers();
    const ws = this.ws;
    this.ws = null;
    if (ws) {
      ws.onopen = ws.onmessage = ws.onclose = null;
      try {
        ws.close(1000);
      } catch {
        /* 已關閉 */
      }
    }
  }

  private open(): void {
    const ws = new WebSocket(this.url ?? defaultUrl());
    this.ws = ws;
    ws.onopen = () => {
      ws.send(JSON.stringify({ type: "auth", token: this.token }));
      this.pingTimer = setInterval(() => {
        if (ws.readyState === 1) ws.send(JSON.stringify({ type: "ping" }));
      }, this.pingIntervalMs);
    };
    ws.onmessage = (ev: MessageEvent) => this.dispatch(ev.data);
    ws.onclose = (ev: CloseEvent) => this.handleClose(ev.code);
  }

  private dispatch(raw: unknown): void {
    let msg: ServerMessage;
    try {
      msg = JSON.parse(String(raw)) as ServerMessage;
    } catch {
      return;
    }
    switch (msg.type) {
      case "snapshot":
        this.failedSince = null;
        this.attempt = 0;
        this.handlers.onSnapshot?.(msg);
        break;
      case "phase_changed":
        this.handlers.onPhaseChanged?.(msg.phase, msg.changedAt);
        break;
      case "groups_updated":
        this.handlers.onGroupsUpdated?.(msg.groups);
        break;
      case "questions_updated":
        this.handlers.onQuestionsUpdated?.(msg.summary);
        break;
      case "view_updated":
        this.handlers.onViewUpdated?.(msg.view);
        break;
      case "kicked":
        // 停止重連；身分清除與提示交給 SessionProvider
        this.kickedNotified = true;
        this.closedByUser = true;
        this.handlers.onKicked?.(msg.message);
        break;
      default:
        break; // pong
    }
  }

  private handleClose(code: number): void {
    this.cleanupTimers();
    this.ws = null;
    if (this.closedByUser) return;
    if (code === CLOSE_KICKED) {
      if (!this.kickedNotified) this.handlers.onKicked?.(KICKED_FALLBACK_MESSAGE);
      return;
    }
    if (code === CLOSE_UNAUTHENTICATED) {
      this.handlers.onSessionInvalid?.();
      return;
    }
    if (code === CLOSE_REPLACED) {
      this.handlers.onReplaced?.();
      return;
    }
    // 異常中斷：1、2、4 秒間隔重試，累計超過寬限期則視為失效
    const now = Date.now();
    if (this.failedSince === null) this.failedSince = now;
    const delay = this.retryDelaysMs[Math.min(this.attempt, this.retryDelaysMs.length - 1)];
    if (now + delay - this.failedSince > this.graceMs) {
      this.handlers.onSessionInvalid?.();
      return;
    }
    this.attempt += 1;
    this.retryTimer = setTimeout(() => {
      this.retryTimer = null;
      if (!this.closedByUser) this.open();
    }, delay);
  }

  private cleanupTimers(): void {
    if (this.pingTimer) clearInterval(this.pingTimer);
    if (this.retryTimer) clearTimeout(this.retryTimer);
    this.pingTimer = this.retryTimer = null;
  }
}
