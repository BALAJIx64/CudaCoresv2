import {
  SAMPLE_COMPARISON,
  SAMPLE_DECISION,
  SAMPLE_EVENT,
  SAMPLE_METRICS,
  SAMPLE_PERCEPTION,
  SAMPLE_SCENARIO,
  SAMPLE_STATE,
  SAMPLE_WEBSOCKET_ENVELOPES,
} from '../fixtures/samples';
import type {
  AgentEvent,
  Comparison,
  Decision,
  DecisionApproval,
  HealthResponse,
  Metrics,
  PerceptionResponse,
  RunRequest,
  RunStatus,
  ScenarioConfig,
  SimulationState,
  WebSocketEnvelope,
} from '../types/contract';
import type { TrafficGridService } from './apiClient';

function clone<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T;
}

/**
 * Contract-fixture provider backed strictly by data/samples/*.json equivalents.
 * Does not fabricate measured simulation outcomes or live camera feeds.
 */
export class MockFixtureProvider implements TrafficGridService {
  readonly isMock = true;

  private activeRun: SimulationState | null = null;
  private events: AgentEvent[] = [];
  private decisions: Decision[] = [];

  async getHealth(): Promise<HealthResponse> {
    return { status: 'ok' };
  }

  async getScenarios(): Promise<ScenarioConfig[]> {
    return [clone(SAMPLE_SCENARIO)];
  }

  async startRun(request: RunRequest): Promise<RunStatus> {
    const state = clone(SAMPLE_STATE);
    state.mode = request.mode;
    state.status = 'running';
    state.run_id = SAMPLE_STATE.run_id;
    this.activeRun = state;
    this.events = [clone(SAMPLE_EVENT)];
    this.decisions = [clone(SAMPLE_DECISION)];
    return { run_id: state.run_id, status: state.status };
  }

  async pauseRun(runId: string): Promise<RunStatus> {
    if (!this.activeRun || this.activeRun.run_id !== runId) {
      return { run_id: runId, status: 'paused' };
    }
    this.activeRun.status = 'paused';
    return { run_id: runId, status: 'paused' };
  }

  async resumeRun(runId: string): Promise<RunStatus> {
    if (!this.activeRun || this.activeRun.run_id !== runId) {
      return { run_id: runId, status: 'running' };
    }
    this.activeRun.status = 'running';
    return { run_id: runId, status: 'running' };
  }

  async stopRun(runId: string): Promise<RunStatus> {
    if (!this.activeRun || this.activeRun.run_id !== runId) {
      return { run_id: runId, status: 'stopped' };
    }
    this.activeRun.status = 'stopped';
    return { run_id: runId, status: 'stopped' };
  }

  async getRunState(runId: string): Promise<SimulationState> {
    if (this.activeRun && this.activeRun.run_id === runId) {
      return clone(this.activeRun);
    }
    const fallback = clone(SAMPLE_STATE);
    fallback.run_id = runId;
    return fallback;
  }

  async getRunEvents(): Promise<AgentEvent[]> {
    if (this.events.length > 0) {
      return clone(this.events);
    }
    return [clone(SAMPLE_EVENT)];
  }

  async getRunDecisions(): Promise<Decision[]> {
    if (this.decisions.length > 0) {
      return clone(this.decisions);
    }
    return [clone(SAMPLE_DECISION)];
  }

  async decideProposal(
    _runId: string,
    decisionId: string,
    approval: DecisionApproval
  ): Promise<Decision> {
    if (this.decisions.length === 0) {
      this.decisions = [clone(SAMPLE_DECISION)];
    }
    const target = this.decisions.find((item) => item.decision_id === decisionId);
    if (!target) {
      throw new Error(`Decision ${decisionId} not found in mock fixture`);
    }
    target.status = approval.approve ? 'approved' : 'rejected';
    return clone(target);
  }

  async getRunMetrics(): Promise<Metrics> {
    return clone(SAMPLE_METRICS);
  }

  async getComparison(): Promise<Comparison> {
    // Comparison fixture intentionally leaves all metrics null and comparable=false
    return clone(SAMPLE_COMPARISON);
  }

  async getPerception(): Promise<PerceptionResponse[]> {
    return clone(SAMPLE_PERCEPTION);
  }

  getSampleWebSocketStream(): WebSocketEnvelope[] {
    return clone(SAMPLE_WEBSOCKET_ENVELOPES);
  }
}
