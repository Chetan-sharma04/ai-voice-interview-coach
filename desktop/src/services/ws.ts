import type { ServerWSEvent } from '../types';
import { WS_BASE } from './api';

export class SessionWebSocketClient {
  private ws: WebSocket | null = null;
  private sessionId: string | null = null;
  private reconnectTimer: number | null = null;
  private closedManually = false;
  private onEvent: (ev: ServerWSEvent) => void;
  private onConnectionChange: (connected: boolean) => void;

  constructor(
    onEvent: (ev: ServerWSEvent) => void,
    onConnectionChange: (connected: boolean) => void
  ) {
    this.onEvent = onEvent;
    this.onConnectionChange = onConnectionChange;
  }

  connect(sessionId: string): void {
    this.disconnect();
    this.sessionId = sessionId;
    this.closedManually = false;
    this.openSocket();
  }

  private openSocket(): void {
    if (!this.sessionId || this.closedManually) return;
    const url = `${WS_BASE}/ws/sessions/${this.sessionId}`;
    const socket = new WebSocket(url);

    socket.onopen = () => {
      this.onConnectionChange(true);
    };

    socket.onmessage = (msg) => {
      try {
        const parsed = JSON.parse(msg.data) as ServerWSEvent;
        if (parsed && parsed.type) {
          this.onEvent(parsed);
        }
      } catch {
        // ignore non-JSON frames
      }
    };

    socket.onclose = () => {
      this.onConnectionChange(false);
      if (!this.closedManually && this.sessionId) {
        this.reconnectTimer = window.setTimeout(() => this.openSocket(), 1500);
      }
    };

    socket.onerror = () => {
      this.onConnectionChange(false);
    };

    this.ws = socket;
  }

  send(type: string, payload: Record<string, unknown> = {}): boolean {
    if (!this.ws || this.ws.readyState !== WebSocket.OPEN) {
      return false;
    }
    this.ws.send(JSON.stringify({ type, payload }));
    return true;
  }

  disconnect(): void {
    this.closedManually = true;
    this.sessionId = null;
    if (this.reconnectTimer !== null) {
      window.clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
    if (this.ws) {
      this.ws.close();
      this.ws = null;
    }
    this.onConnectionChange(false);
  }
}
