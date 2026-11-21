/** 可程式控制的假 WebSocket；測試時以 FakeWebSocket.install() 替換 globalThis.WebSocket。 */
export class FakeWebSocket {
  static instances: FakeWebSocket[] = [];
  private static original: typeof WebSocket | undefined;

  static install(): void {
    FakeWebSocket.original = globalThis.WebSocket;
    FakeWebSocket.instances = [];
    (globalThis as unknown as { WebSocket: unknown }).WebSocket = FakeWebSocket;
  }

  static restore(): void {
    if (FakeWebSocket.original) globalThis.WebSocket = FakeWebSocket.original;
    FakeWebSocket.instances = [];
  }

  static get last(): FakeWebSocket {
    return FakeWebSocket.instances[FakeWebSocket.instances.length - 1];
  }

  url: string;
  readyState = 0;
  sent: string[] = [];
  onopen: ((ev?: unknown) => void) | null = null;
  onmessage: ((ev: { data: string }) => void) | null = null;
  onclose: ((ev: { code: number }) => void) | null = null;

  constructor(url: string) {
    this.url = url;
    FakeWebSocket.instances.push(this);
  }

  send(data: string): void {
    this.sent.push(data);
  }

  sentMessages(): Array<Record<string, unknown>> {
    return this.sent.map((s) => JSON.parse(s));
  }

  close(code = 1000): void {
    this.simulateClose(code);
  }

  simulateOpen(): void {
    this.readyState = 1;
    this.onopen?.();
  }

  simulateMessage(msg: unknown): void {
    this.onmessage?.({ data: JSON.stringify(msg) });
  }

  simulateClose(code: number): void {
    this.readyState = 3;
    this.onclose?.({ code });
  }
}
