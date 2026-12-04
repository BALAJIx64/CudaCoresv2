import type { WebSocketEnvelope } from '../types/contract';
import { getWsBaseUrl } from './config';

export type WsConnectionState = 'disconnected' | 'connecting' | 'connected' | 'reconnecting';

export interface SequenceAcceptResult {
  accepted: boolean;
  reason?: 'run_mismatch' | 'stale_sequence' | 'invalid_envelope';
}

const VALID_TYPES = new Set(['state', 'event', 'decision', 'metrics', 'status']);

export function isWebSocketEnvelope(raw: unknown): raw is WebSocketEnvelope {
  if (typeof raw !== 'object' || raw === null) {
    return false;
  }
  const obj = raw as Record<string, unknown>;
  return (
    typeof obj.type === 'string' &&
    VALID_TYPES.has(obj.type) &&
    typeof obj.run_id === 'string' &&
    obj.run_id.length > 0 &&
    typeof obj.sequence === 'number' &&
    Number.isInteger(obj.sequence) &&
    obj.sequence >= 0 &&
    'payload' in obj &&
    obj.payload !== null &&
    typeof obj.payload === 'object'
  );
}

/**
 * Enforces strictly increasing sequence numbers per run_id.
 */
export class SequenceTracker {
  private runId: string;
  private lastSequence: number | null = null;
  private staleCount = 0;

  constructor(runId: string) {
    this.runId = runId;
  }

  reset(runId: string): void {
    this.runId = runId;
    this.lastSequence = null;
    this.staleCount = 0;
  }

  getLastSequence(): number | null {
    return this.lastSequence;
  }

  getStaleCount(): number {
    return this.staleCount;
  }

  accept(envelope: unknown): SequenceAcceptResult {
    if (!isWebSocketEnvelope(envelope)) {
      return { accepted: false, reason: 'invalid_envelope' };
    }
    if (envelope.run_id !== this.runId) {
      return { accepted: false, reason: 'run_mismatch' };
    }
    if (this.lastSequence !== null && envelope.sequence <= this.lastSequence) {
      this.staleCount += 1;
      return { accepted: false, reason: 'stale_sequence' };
    }
    this.lastSequence = envelope.sequence;
    return { accepted: true };
  }
}

export interface RunWebSocketCallbacks {
  onEnvelope: (envelope: WebSocketEnvelope) => void;
  onStatusChange: (status: WsConnectionState) => void;
  onStaleEnvelope?: (sequence: number, lastSequence: number | null) => void;
  onError?: (message: string) => void;
  onReconnect?: () => void;
}

export interface RunWebSocketOptions {
  wsBaseUrl?: string;
  maxReconnectDelayMs?: number;
  baseReconnectDelayMs?: number;
  webSocketFactory?: (url: string) => WebSocket;
}

/**
 * Resilient WebSocket client for /ws/runs/{id} with sequence checking and exponential backoff.
 */
export class RunWebSocketClient {
  private readonly runId: string;
  private readonly callbacks: RunWebSocketCallbacks;
  private readonly wsBaseUrl: string;
  private readonly baseReconnectDelayMs: number;
  private readonly maxReconnectDelayMs: number;
  private readonly webSocketFactory: (url: string) => WebSocket;
  private readonly tracker: SequenceTracker;

  private socket: WebSocket | null = null;
  private manuallyClosed = false;
  private reconnectAttempts = 0;
  private hasConnectedOnce = false;
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null;

  constructor(runId: string, callbacks: RunWebSocketCallbacks, options: RunWebSocketOptions = {}) {
    this.runId = runId;
    this.callbacks = callbacks;
    this.wsBaseUrl = (options.wsBaseUrl ?? getWsBaseUrl()).replace(/\/+$/, '');
    this.baseReconnectDelayMs = options.baseReconnectDelayMs ?? 1000;
    this.maxReconnectDelayMs = options.maxReconnectDelayMs ?? 10000;
    this.webSocketFactory = options.webSocketFactory ?? ((url) => new WebSocket(url));
    this.tracker = new SequenceTracker(runId);
  }

  getLastSequence(): number | null {
    return this.tracker.getLastSequence();
  }

  getStaleCount(): number {
    return this.tracker.getStaleCount();
  }

  connect(): void {
    this.clearReconnectTimer();
    this.manuallyClosed = false;
    this.callbacks.onStatusChange(this.hasConnectedOnce ? 'reconnecting' : 'connecting');

    const url = `${this.wsBaseUrl}/runs/${encodeURIComponent(this.runId)}`;
    let ws: WebSocket;
    try {
      ws = this.webSocketFactory(url);
    } catch (error) {
      this.callbacks.onError?.(error instanceof Error ? error.message : 'Failed to open WebSocket');
      this.scheduleReconnect();
      return;
    }

    this.socket = ws;

    ws.onopen = () => {
      const wasReconnect = this.hasConnectedOnce;
      this.hasConnectedOnce = true;
      this.reconnectAttempts = 0;
      this.callbacks.onStatusChange('connected');
      if (wasReconnect) {
        this.callbacks.onReconnect?.();
      }
    };

    ws.onmessage = (event) => {
      let parsed: unknown;
      try {
        parsed = JSON.parse(String(event.data));
      } catch {
        this.callbacks.onError?.('Received malformed JSON over WebSocket');
        return;
      }

      const prevSequence = this.tracker.getLastSequence();
      const result = this.tracker.accept(parsed);
      if (!result.accepted) {
        if (result.reason === 'stale_sequence' && isWebSocketEnvelope(parsed)) {
          this.callbacks.onStaleEnvelope?.(parsed.sequence, prevSequence);
        }
        return;
      }

      this.callbacks.onEnvelope(parsed as WebSocketEnvelope);
    };

    ws.onerror = () => {
      this.callbacks.onError?.('WebSocket transport error');
    };

    ws.onclose = () => {
      this.socket = null;
      if (this.manuallyClosed) {
        this.callbacks.onStatusChange('disconnected');
        return;
      }
      this.scheduleReconnect();
    };
  }

  private scheduleReconnect(): void {
    this.clearReconnectTimer();
    if (this.manuallyClosed) {
      return;
    }
    this.callbacks.onStatusChange('reconnecting');
    const delay = Math.min(
      this.baseReconnectDelayMs * Math.pow(2, this.reconnectAttempts),
      this.maxReconnectDelayMs
    );
    this.reconnectAttempts += 1;
    this.reconnectTimer = setTimeout(() => {
      this.connect();
    }, delay);
  }

  private clearReconnectTimer(): void {
    if (this.reconnectTimer !== null) {
      clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
  }

  disconnect(): void {
    this.manuallyClosed = true;
    this.clearReconnectTimer();
    if (this.socket) {
      this.socket.close();
      this.socket = null;
    }
    this.callbacks.onStatusChange('disconnected');
  }
}
