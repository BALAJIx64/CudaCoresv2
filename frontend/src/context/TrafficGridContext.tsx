import React, { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { ApiError, RestApiClient, type TrafficGridService } from '../services/apiClient';
import { MockFixtureProvider } from '../services/mockProvider';
import { RunWebSocketClient, type WsConnectionState } from '../services/wsClient';
import type {
  AgentEvent,
  Comparison,
  Decision,
  Metrics,
  Mode,
  PerceptionResponse,
  RunRequest,
  RunStatusValue,
  ScenarioConfig,
  SimulationState,
  WebSocketEnvelope,
} from '../types/contract';

export type DataSourceMode = 'live' | 'mock';
export type BackendHealthStatus = 'checking' | 'online' | 'offline';
export type PageId = 'command' | 'cctv' | 'simulation' | 'agents' | 'analytics';

export interface TrackedRun {
  run_id: string;
  scenario_id: string;
  mode: Mode;
  seed: number;
  status: RunStatusValue;
}

export interface MetricsPoint {
  simulation_time_s: number;
  active_vehicles: number | null;
  completed_trips: number | null;
  total_waiting_vehicle_s: number | null;
  max_queue_vehicles: number | null;
  departed_vehicles: number | null;
  pending_departures: number | null;
}

export interface TrafficGridContextValue {
  dataSourceMode: DataSourceMode;
  setDataSourceMode: (mode: DataSourceMode) => void;
  isMock: boolean;
  backendHealth: BackendHealthStatus;
  backendError: string | null;
  checkBackendHealth: () => Promise<boolean>;

  scenarios: ScenarioConfig[];
  scenariosLoading: boolean;
  scenariosError: string | null;
  refreshScenarios: () => Promise<void>;

  perception: PerceptionResponse[];
  perceptionLoading: boolean;
  perceptionError: string | null;
  refreshPerception: () => Promise<void>;

  activeRunId: string | null;
  runState: SimulationState | null;
  events: AgentEvent[];
  decisions: Decision[];
  metrics: Metrics | null;
  metricsHistory: MetricsPoint[];
  trackedRuns: TrackedRun[];

  wsStatus: WsConnectionState;
  wsLastSequence: number | null;
  wsStaleCount: number;
  wsError: string | null;

  comparison: Comparison | null;
  comparisonLoading: boolean;
  comparisonError: string | null;
  fetchComparison: (baselineId: string, aiId: string) => Promise<void>;

  actionLoading: boolean;
  actionError: string | null;
  clearActionError: () => void;

  startRun: (request: RunRequest) => Promise<void>;
  pauseRun: () => Promise<void>;
  resumeRun: () => Promise<void>;
  stopRun: () => Promise<void>;
  resyncActiveRun: () => Promise<void>;
  approveOrRejectDecision: (decisionId: string, approve: boolean) => Promise<void>;
  replaySampleWebSocket: () => void;
}

const TrafficGridContext = createContext<TrafficGridContextValue | null>(null);

function formatError(err: unknown): string {
  if (err instanceof ApiError) {
    return `${err.detail} (HTTP ${err.status})`;
  }
  if (err instanceof Error) {
    return err.message;
  }
  return 'Unexpected error';
}

function upsertEvent(list: AgentEvent[], incoming: AgentEvent): AgentEvent[] {
  const index = list.findIndex((item) => item.event_id === incoming.event_id);
  if (index >= 0) {
    const next = [...list];
    next[index] = incoming;
    return next;
  }
  return [incoming, ...list];
}

function upsertDecision(list: Decision[], incoming: Decision): Decision[] {
  const index = list.findIndex((item) => item.decision_id === incoming.decision_id);
  if (index >= 0) {
    const next = [...list];
    next[index] = incoming;
    return next;
  }
  return [incoming, ...list];
}

function appendMetricsPoint(history: MetricsPoint[], timeS: number, metrics: Metrics): MetricsPoint[] {
  const point: MetricsPoint = {
    simulation_time_s: timeS,
    active_vehicles: metrics.active_vehicles,
    completed_trips: metrics.completed_trips,
    total_waiting_vehicle_s: metrics.total_waiting_vehicle_s,
    max_queue_vehicles: metrics.max_queue_vehicles,
    departed_vehicles: metrics.departed_vehicles,
    pending_departures: metrics.pending_departures,
  };
  const last = history[history.length - 1];
  if (last && last.simulation_time_s === timeS) {
    const next = [...history];
    next[next.length - 1] = point;
    return next;
  }
  return [...history, point].slice(-360);
}

export interface TrafficGridProviderProps {
  children: React.ReactNode;
  liveService?: TrafficGridService;
  mockService?: TrafficGridService;
  initialDataSourceMode?: DataSourceMode;
}

export function TrafficGridProvider({
  children,
  liveService,
  mockService,
  initialDataSourceMode = 'live',
}: TrafficGridProviderProps) {
  const liveClient = useMemo(() => liveService ?? new RestApiClient(), [liveService]);
  const mockClient = useMemo(() => mockService ?? new MockFixtureProvider(), [mockService]);

  const [dataSourceMode, setDataSourceModeState] = useState<DataSourceMode>(initialDataSourceMode);
  const service = dataSourceMode === 'mock' ? mockClient : liveClient;
  const isMock = dataSourceMode === 'mock';

  const [backendHealth, setBackendHealth] = useState<BackendHealthStatus>('checking');
  const [backendError, setBackendError] = useState<string | null>(null);

  const [scenarios, setScenarios] = useState<ScenarioConfig[]>([]);
  const [scenariosLoading, setScenariosLoading] = useState(false);
  const [scenariosError, setScenariosError] = useState<string | null>(null);

  const [perception, setPerception] = useState<PerceptionResponse[]>([]);
  const [perceptionLoading, setPerceptionLoading] = useState(false);
  const [perceptionError, setPerceptionError] = useState<string | null>(null);

  const [activeRunId, setActiveRunId] = useState<string | null>(null);
  const [runState, setRunState] = useState<SimulationState | null>(null);
  const [events, setEvents] = useState<AgentEvent[]>([]);
  const [decisions, setDecisions] = useState<Decision[]>([]);
  const [metrics, setMetrics] = useState<Metrics | null>(null);
  const [metricsHistory, setMetricsHistory] = useState<MetricsPoint[]>([]);
  const [trackedRuns, setTrackedRuns] = useState<TrackedRun[]>([]);

  const [wsStatus, setWsStatus] = useState<WsConnectionState>('disconnected');
  const [wsLastSequence, setWsLastSequence] = useState<number | null>(null);
  const [wsStaleCount, setWsStaleCount] = useState(0);
  const [wsError, setWsError] = useState<string | null>(null);

  const [comparison, setComparison] = useState<Comparison | null>(null);
  const [comparisonLoading, setComparisonLoading] = useState(false);
  const [comparisonError, setComparisonError] = useState<string | null>(null);

  const [actionLoading, setActionLoading] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  const wsRef = useRef<RunWebSocketClient | null>(null);
  const lastTimeRef = useRef<number>(0);

  const disconnectWs = useCallback(() => {
    if (wsRef.current) {
      wsRef.current.disconnect();
      wsRef.current = null;
    }
    setWsStatus('disconnected');
  }, []);

  const setDataSourceMode = useCallback(
    (nextMode: DataSourceMode) => {
      disconnectWs();
      setActiveRunId(null);
      setRunState(null);
      setEvents([]);
      setDecisions([]);
      setMetrics(null);
      setMetricsHistory([]);
      setComparison(null);
      setComparisonError(null);
      setActionError(null);
      setWsLastSequence(null);
      setWsStaleCount(0);
      setWsError(null);
      setDataSourceModeState(nextMode);
    },
    [disconnectWs]
  );

  const checkBackendHealth = useCallback(async (): Promise<boolean> => {
    setBackendHealth('checking');
    setBackendError(null);
    try {
      await liveClient.getHealth();
      setBackendHealth('online');
      return true;
    } catch (err) {
      setBackendHealth('offline');
      setBackendError(formatError(err));
      return false;
    }
  }, [liveClient]);

  const refreshScenarios = useCallback(async () => {
    setScenariosLoading(true);
    setScenariosError(null);
    try {
      const data = await service.getScenarios();
      setScenarios(data);
    } catch (err) {
      setScenarios([]);
      setScenariosError(formatError(err));
    } finally {
      setScenariosLoading(false);
    }
  }, [service]);

  const refreshPerception = useCallback(async () => {
    setPerceptionLoading(true);
    setPerceptionError(null);
    try {
      const data = await service.getPerception();
      setPerception(data);
    } catch (err) {
      setPerception([]);
      setPerceptionError(formatError(err));
    } finally {
      setPerceptionLoading(false);
    }
  }, [service]);

  const syncRunSnapshot = useCallback(
    async (runId: string) => {
      const [nextState, nextEvents, nextDecisions, nextMetrics] = await Promise.all([
        service.getRunState(runId),
        service.getRunEvents(runId),
        service.getRunDecisions(runId),
        service.getRunMetrics(runId),
      ]);
      setRunState(nextState);
      lastTimeRef.current = nextState.simulation_time_s;
      setEvents(nextEvents);
      setDecisions(nextDecisions);
      setMetrics(nextMetrics);
      if (!service.isMock) {
        setMetricsHistory((prev) =>
          appendMetricsPoint(prev, nextState.simulation_time_s, nextMetrics)
        );
      }
      setTrackedRuns((prev) =>
        prev.map((item) => (item.run_id === runId ? { ...item, status: nextState.status } : item))
      );
    },
    [service]
  );

  const handleWsEnvelope = useCallback(
    (envelope: WebSocketEnvelope) => {
      setWsLastSequence(envelope.sequence);
      setWsError(null);

      switch (envelope.type) {
        case 'state': {
          const state = envelope.payload;
          setRunState(state);
          lastTimeRef.current = state.simulation_time_s;
          setMetrics(state.metrics);
          if (!isMock) {
            setMetricsHistory((prev) =>
              appendMetricsPoint(prev, state.simulation_time_s, state.metrics)
            );
          }
          setTrackedRuns((prev) =>
            prev.map((r) => (r.run_id === state.run_id ? { ...r, status: state.status } : r))
          );
          break;
        }
        case 'event':
          setEvents((prev) => upsertEvent(prev, envelope.payload));
          break;
        case 'decision':
          setDecisions((prev) => upsertDecision(prev, envelope.payload));
          break;
        case 'metrics':
          setMetrics(envelope.payload);
          setRunState((prev) => (prev ? { ...prev, metrics: envelope.payload } : prev));
          if (!isMock) {
            setMetricsHistory((prev) =>
              appendMetricsPoint(prev, lastTimeRef.current, envelope.payload)
            );
          }
          break;
        case 'status': {
          const nextStatus = envelope.payload.status;
          setRunState((prev) => (prev ? { ...prev, status: nextStatus } : prev));
          setTrackedRuns((prev) =>
            prev.map((r) => (r.run_id === envelope.run_id ? { ...r, status: nextStatus } : r))
          );
          if (nextStatus === 'completed' || nextStatus === 'stopped' || nextStatus === 'error') {
            wsRef.current?.disconnect();
          }
          break;
        }
      }
    },
    [isMock]
  );

  const connectRunWs = useCallback(
    (runId: string) => {
      disconnectWs();
      setWsLastSequence(null);
      setWsStaleCount(0);
      setWsError(null);

      const client = new RunWebSocketClient(runId, {
        onEnvelope: handleWsEnvelope,
        onStatusChange: (status) => setWsStatus(status),
        onStaleEnvelope: () => {
          setWsStaleCount((c) => c + 1);
        },
        onError: (msg) => setWsError(msg),
        onReconnect: () => {
          void syncRunSnapshot(runId).catch((err) => {
            setActionError(`Reconnect snapshot sync failed: ${formatError(err)}`);
          });
        },
      });
      wsRef.current = client;
      client.connect();
    },
    [disconnectWs, handleWsEnvelope, syncRunSnapshot]
  );

  useEffect(() => {
    void checkBackendHealth();
    void refreshScenarios();
    void refreshPerception();
  }, [checkBackendHealth, refreshScenarios, refreshPerception]);

  useEffect(() => {
    if (isMock) {
      // Load initial comparison fixture notice in mock mode
      void mockClient.getComparison('', '').then(setComparison).catch(() => undefined);
    }
  }, [isMock, mockClient]);

  useEffect(() => {
    return () => {
      wsRef.current?.disconnect();
    };
  }, []);

  const startRun = useCallback(
    async (request: RunRequest) => {
      setActionLoading(true);
      setActionError(null);
      try {
        const result = await service.startRun(request);
        setActiveRunId(result.run_id);
        setMetricsHistory([]);
        setTrackedRuns((prev) => {
          const filtered = prev.filter((r) => r.run_id !== result.run_id);
          return [
            {
              run_id: result.run_id,
              scenario_id: request.scenario_id,
              mode: request.mode,
              seed: request.seed,
              status: result.status,
            },
            ...filtered,
          ];
        });
        await syncRunSnapshot(result.run_id);
        if (!service.isMock) {
          connectRunWs(result.run_id);
        } else {
          setWsStatus('disconnected');
        }
      } catch (err) {
        setActionError(formatError(err));
      } finally {
        setActionLoading(false);
      }
    },
    [service, syncRunSnapshot, connectRunWs]
  );

  const pauseRun = useCallback(async () => {
    if (!activeRunId) return;
    setActionLoading(true);
    setActionError(null);
    try {
      const res = await service.pauseRun(activeRunId);
      setRunState((prev) => (prev ? { ...prev, status: res.status } : prev));
      setTrackedRuns((prev) =>
        prev.map((r) => (r.run_id === activeRunId ? { ...r, status: res.status } : r))
      );
    } catch (err) {
      setActionError(formatError(err));
    } finally {
      setActionLoading(false);
    }
  }, [activeRunId, service]);

  const resumeRun = useCallback(async () => {
    if (!activeRunId) return;
    setActionLoading(true);
    setActionError(null);
    try {
      const res = await service.resumeRun(activeRunId);
      setRunState((prev) => (prev ? { ...prev, status: res.status } : prev));
      setTrackedRuns((prev) =>
        prev.map((r) => (r.run_id === activeRunId ? { ...r, status: res.status } : r))
      );
      if (!service.isMock && wsStatus === 'disconnected') {
        connectRunWs(activeRunId);
      }
    } catch (err) {
      setActionError(formatError(err));
    } finally {
      setActionLoading(false);
    }
  }, [activeRunId, service, wsStatus, connectRunWs]);

  const stopRun = useCallback(async () => {
    if (!activeRunId) return;
    setActionLoading(true);
    setActionError(null);
    try {
      const res = await service.stopRun(activeRunId);
      disconnectWs();
      setRunState((prev) => (prev ? { ...prev, status: res.status } : prev));
      setTrackedRuns((prev) =>
        prev.map((r) => (r.run_id === activeRunId ? { ...r, status: res.status } : r))
      );
    } catch (err) {
      setActionError(formatError(err));
    } finally {
      setActionLoading(false);
    }
  }, [activeRunId, service, disconnectWs]);

  const resyncActiveRun = useCallback(async () => {
    if (!activeRunId) return;
    setActionLoading(true);
    setActionError(null);
    try {
      await syncRunSnapshot(activeRunId);
    } catch (err) {
      setActionError(formatError(err));
    } finally {
      setActionLoading(false);
    }
  }, [activeRunId, syncRunSnapshot]);

  const approveOrRejectDecision = useCallback(
    async (decisionId: string, approve: boolean) => {
      if (!activeRunId) return;
      setActionLoading(true);
      setActionError(null);
      try {
        const updated = await service.decideProposal(activeRunId, decisionId, { approve });
        setDecisions((prev) => upsertDecision(prev, updated));
      } catch (err) {
        setActionError(formatError(err));
      } finally {
        setActionLoading(false);
      }
    },
    [activeRunId, service]
  );

  const fetchComparison = useCallback(
    async (baselineId: string, aiId: string) => {
      setComparisonLoading(true);
      setComparisonError(null);
      try {
        const data = await service.getComparison(baselineId, aiId);
        setComparison(data);
      } catch (err) {
        setComparison(null);
        setComparisonError(formatError(err));
      } finally {
        setComparisonLoading(false);
      }
    },
    [service]
  );

  const replaySampleWebSocket = useCallback(() => {
    if (!(mockClient instanceof MockFixtureProvider)) {
      return;
    }
    const envelopes = mockClient.getSampleWebSocketStream();
    for (const env of envelopes) {
      handleWsEnvelope(env);
    }
  }, [mockClient, handleWsEnvelope]);

  const value: TrafficGridContextValue = {
    dataSourceMode,
    setDataSourceMode,
    isMock,
    backendHealth,
    backendError,
    checkBackendHealth,
    scenarios,
    scenariosLoading,
    scenariosError,
    refreshScenarios,
    perception,
    perceptionLoading,
    perceptionError,
    refreshPerception,
    activeRunId,
    runState,
    events,
    decisions,
    metrics,
    metricsHistory,
    trackedRuns,
    wsStatus,
    wsLastSequence,
    wsStaleCount,
    wsError,
    comparison,
    comparisonLoading,
    comparisonError,
    fetchComparison,
    actionLoading,
    actionError,
    clearActionError: () => setActionError(null),
    startRun,
    pauseRun,
    resumeRun,
    stopRun,
    resyncActiveRun,
    approveOrRejectDecision,
    replaySampleWebSocket,
  };

  return <TrafficGridContext.Provider value={value}>{children}</TrafficGridContext.Provider>;
}

export function useTrafficGrid(): TrafficGridContextValue {
  const ctx = useContext(TrafficGridContext);
  if (!ctx) {
    throw new Error('useTrafficGrid must be used within TrafficGridProvider');
  }
  return ctx;
}
