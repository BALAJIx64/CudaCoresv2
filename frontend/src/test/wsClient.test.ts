import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { SAMPLE_WEBSOCKET_ENVELOPES } from '../fixtures/samples';
import { RunWebSocketClient, SequenceTracker, type WsConnectionState } from '../services/wsClient';
import type { WebSocketEnvelope } from '../types/contract';

class MockSocket {
  onopen: (() => void) | null = null;
  onmessage: ((event: { data: string }) => void) | null = null;
  onerror: (() => void) | null = null;
  onclose: (() => void) | null = null;
  closed = false;

  close() {
    this.closed = true;
    this.onclose?.();
  }
}

describe('SequenceTracker', () => {
  it('accepts strictly increasing sequences and drops stale/mismatched envelopes', () => {
    const tracker = new SequenceTracker('run1');

    expect(tracker.accept(SAMPLE_WEBSOCKET_ENVELOPES[0])).toEqual({ accepted: true });
    expect(tracker.accept(SAMPLE_WEBSOCKET_ENVELOPES[1])).toEqual({ accepted: true });

    // Duplicate & out-of-order stale sequences
    expect(tracker.accept(SAMPLE_WEBSOCKET_ENVELOPES[1])).toEqual({
      accepted: false,
      reason: 'stale_sequence',
    });
    expect(tracker.accept(SAMPLE_WEBSOCKET_ENVELOPES[0])).toEqual({
      accepted: false,
      reason: 'stale_sequence',
    });
    expect(tracker.getStaleCount()).toBe(2);

    // Wrong run_id
    expect(
      tracker.accept({
        ...SAMPLE_WEBSOCKET_ENVELOPES[2],
        run_id: 'other_run',
      })
    ).toEqual({ accepted: false, reason: 'run_mismatch' });

    // Invalid payload
    expect(tracker.accept({ type: 'unknown' })).toEqual({
      accepted: false,
      reason: 'invalid_envelope',
    });
  });
});

describe('RunWebSocketClient', () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('delivers ordered envelopes, drops stale ones, and reconnects with sync callback', () => {
    const sockets: MockSocket[] = [];
    const received: WebSocketEnvelope[] = [];
    const statuses: WsConnectionState[] = [];
    const staleCalls: number[] = [];
    let reconnectCalls = 0;

    const client = new RunWebSocketClient(
      'run1',
      {
        onEnvelope: (env) => received.push(env),
        onStatusChange: (s) => statuses.push(s),
        onStaleEnvelope: (seq) => staleCalls.push(seq),
        onReconnect: () => {
          reconnectCalls += 1;
        },
      },
      {
        wsBaseUrl: 'ws://localhost:8000/ws',
        baseReconnectDelayMs: 500,
        webSocketFactory: () => {
          const s = new MockSocket();
          sockets.push(s);
          return s as unknown as WebSocket;
        },
      }
    );

    client.connect();
    expect(sockets).toHaveLength(1);
    sockets[0].onopen?.();
    expect(statuses).toContain('connected');

    sockets[0].onmessage?.({ data: JSON.stringify(SAMPLE_WEBSOCKET_ENVELOPES[0]) });
    sockets[0].onmessage?.({ data: JSON.stringify(SAMPLE_WEBSOCKET_ENVELOPES[1]) });
    // Stale replay of seq 1
    sockets[0].onmessage?.({ data: JSON.stringify(SAMPLE_WEBSOCKET_ENVELOPES[0]) });

    expect(received).toHaveLength(2);
    expect(staleCalls).toEqual([1]);

    // Unexpected close triggers reconnect
    sockets[0].onclose?.();
    expect(statuses[statuses.length - 1]).toBe('reconnecting');

    vi.advanceTimersByTime(500);
    expect(sockets).toHaveLength(2);
    sockets[1].onopen?.();
    expect(reconnectCalls).toBe(1);

    client.disconnect();
    expect(statuses[statuses.length - 1]).toBe('disconnected');
  });
});
