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
} from '../types/contract';
import { getApiBaseUrl } from './config';

export class ApiError extends Error {
  readonly status: number;
  readonly detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = 'ApiError';
    this.status = status;
    this.detail = detail;
  }
}

export interface TrafficGridService {
  readonly isMock: boolean;
  getHealth(signal?: AbortSignal): Promise<HealthResponse>;
  getScenarios(signal?: AbortSignal): Promise<ScenarioConfig[]>;
  startRun(request: RunRequest, signal?: AbortSignal): Promise<RunStatus>;
  pauseRun(runId: string, signal?: AbortSignal): Promise<RunStatus>;
  resumeRun(runId: string, signal?: AbortSignal): Promise<RunStatus>;
  stopRun(runId: string, signal?: AbortSignal): Promise<RunStatus>;
  getRunState(runId: string, signal?: AbortSignal): Promise<SimulationState>;
  getRunEvents(runId: string, signal?: AbortSignal): Promise<AgentEvent[]>;
  getRunDecisions(runId: string, signal?: AbortSignal): Promise<Decision[]>;
  decideProposal(
    runId: string,
    decisionId: string,
    approval: DecisionApproval,
    signal?: AbortSignal
  ): Promise<Decision>;
  getRunMetrics(runId: string, signal?: AbortSignal): Promise<Metrics>;
  getComparison(baselineId: string, aiId: string, signal?: AbortSignal): Promise<Comparison>;
  getPerception(signal?: AbortSignal): Promise<PerceptionResponse[]>;
}

async function parseErrorDetail(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: unknown; message?: unknown };
    if (typeof body?.detail === 'string') {
      return body.detail;
    }
    if (Array.isArray(body?.detail)) {
      return body.detail
        .map((item) =>
          typeof item === 'object' && item !== null && 'msg' in item
            ? String((item as { msg: unknown }).msg)
            : JSON.stringify(item)
        )
        .join('; ');
    }
    if (typeof body?.message === 'string') {
      return body.message;
    }
  } catch {
    // Fall back to statusText
  }
  return response.statusText || `HTTP ${response.status}`;
}

export class RestApiClient implements TrafficGridService {
  readonly isMock = false;
  private readonly baseUrl: string;
  private readonly fetchImpl: typeof fetch;

  constructor(baseUrl = getApiBaseUrl(), fetchImpl: typeof fetch = (...args) => fetch(...args)) {
    this.baseUrl = baseUrl.replace(/\/+$/, '');
    this.fetchImpl = fetchImpl;
  }

  private async request<T>(path: string, init?: RequestInit): Promise<T> {
    const url = `${this.baseUrl}${path}`;
    const response = await this.fetchImpl(url, {
      ...init,
      headers: {
        'Content-Type': 'application/json',
        ...(init?.headers ?? {}),
      },
    });

    if (!response.ok) {
      const detail = await parseErrorDetail(response);
      throw new ApiError(response.status, detail);
    }

    return (await response.json()) as T;
  }

  getHealth(signal?: AbortSignal): Promise<HealthResponse> {
    return this.request<HealthResponse>('/health', { method: 'GET', signal });
  }

  getScenarios(signal?: AbortSignal): Promise<ScenarioConfig[]> {
    return this.request<ScenarioConfig[]>('/scenarios', { method: 'GET', signal });
  }

  startRun(request: RunRequest, signal?: AbortSignal): Promise<RunStatus> {
    return this.request<RunStatus>('/runs', {
      method: 'POST',
      body: JSON.stringify(request),
      signal,
    });
  }

  pauseRun(runId: string, signal?: AbortSignal): Promise<RunStatus> {
    return this.request<RunStatus>(`/runs/${encodeURIComponent(runId)}/pause`, {
      method: 'POST',
      signal,
    });
  }

  resumeRun(runId: string, signal?: AbortSignal): Promise<RunStatus> {
    return this.request<RunStatus>(`/runs/${encodeURIComponent(runId)}/resume`, {
      method: 'POST',
      signal,
    });
  }

  stopRun(runId: string, signal?: AbortSignal): Promise<RunStatus> {
    return this.request<RunStatus>(`/runs/${encodeURIComponent(runId)}/stop`, {
      method: 'POST',
      signal,
    });
  }

  getRunState(runId: string, signal?: AbortSignal): Promise<SimulationState> {
    return this.request<SimulationState>(`/runs/${encodeURIComponent(runId)}/state`, {
      method: 'GET',
      signal,
    });
  }

  getRunEvents(runId: string, signal?: AbortSignal): Promise<AgentEvent[]> {
    return this.request<AgentEvent[]>(`/runs/${encodeURIComponent(runId)}/events`, {
      method: 'GET',
      signal,
    });
  }

  getRunDecisions(runId: string, signal?: AbortSignal): Promise<Decision[]> {
    return this.request<Decision[]>(`/runs/${encodeURIComponent(runId)}/decisions`, {
      method: 'GET',
      signal,
    });
  }

  decideProposal(
    runId: string,
    decisionId: string,
    approval: DecisionApproval,
    signal?: AbortSignal
  ): Promise<Decision> {
    return this.request<Decision>(
      `/runs/${encodeURIComponent(runId)}/decisions/${encodeURIComponent(decisionId)}`,
      {
        method: 'POST',
        body: JSON.stringify(approval),
        signal,
      }
    );
  }

  getRunMetrics(runId: string, signal?: AbortSignal): Promise<Metrics> {
    return this.request<Metrics>(`/runs/${encodeURIComponent(runId)}/metrics`, {
      method: 'GET',
      signal,
    });
  }

  getComparison(baselineId: string, aiId: string, signal?: AbortSignal): Promise<Comparison> {
    const params = new URLSearchParams({
      baseline_id: baselineId,
      ai_id: aiId,
    });
    return this.request<Comparison>(`/comparison?${params.toString()}`, {
      method: 'GET',
      signal,
    });
  }

  getPerception(signal?: AbortSignal): Promise<PerceptionResponse[]> {
    return this.request<PerceptionResponse[]>('/perception', {
      method: 'GET',
      signal,
    });
  }
}
