import { useState } from 'react';
import { AlertTriangle, CameraOff, Film, RefreshCw, ShieldAlert } from 'lucide-react';
import { useTrafficGrid } from '../context/TrafficGridContext';
import { resolveBackendMediaUrl } from '../services/config';
import { formatNullableNumber } from '../utils/formatters';

export function CctvMonitoringPage() {
  const { isMock, perception, perceptionLoading, perceptionError, refreshPerception } =
    useTrafficGrid();
  const [selectedIdx, setSelectedIdx] = useState(0);

  const selected = perception[selectedIdx] ?? perception[0] ?? null;
  const videoUrl = selected ? resolveBackendMediaUrl(selected.annotated_video_url) : null;

  return (
    <div className="space-y-5">
      {/* Explicit Prerecorded Footage Disclaimer */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-500/40 bg-amber-500/10 p-4 text-xs text-amber-200">
        <div className="flex items-start gap-2.5">
          <Film className="mt-0.5 h-4 w-4 shrink-0 text-amber-300" />
          <div>
            <div className="font-semibold uppercase tracking-wide text-amber-100">
              Prerecorded CCTV Observations Only — Not Live Cameras
            </div>
            <p className="mt-0.5 text-amber-200/90">
              Clips are independent prerecorded observations processed offline. Recorded video
              never changes in response to simulation signal commands, and suspected incidents
              require operator confirmation.
            </p>
          </div>
        </div>

        <button
          type="button"
          disabled={perceptionLoading}
          onClick={() => void refreshPerception()}
          className="inline-flex items-center gap-1.5 rounded-md border border-amber-400/40 bg-amber-500/15 px-3 py-1.5 text-xs font-medium text-amber-100 hover:bg-amber-500/25 disabled:opacity-50"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${perceptionLoading ? 'animate-spin' : ''}`} />
          Refresh Observations
        </button>
      </div>

      {perceptionError ? (
        <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-200">
          Failed to fetch perception outputs: {perceptionError}
        </div>
      ) : null}

      {perceptionLoading && perception.length === 0 ? (
        <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-8 text-center text-sm text-slate-400">
          Loading prerecorded perception observations…
        </div>
      ) : perception.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-800 bg-slate-900/40 p-8 text-center text-sm text-slate-400">
          No prerecorded perception JSON outputs returned by backend (`GET /perception`).
        </div>
      ) : (
        <div className="grid gap-4 lg:grid-cols-[300px_minmax(0,1fr)]">
          {/* Feed Selector */}
          <aside className="space-y-2.5">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
              Recorded Feeds ({perception.length})
            </h2>
            {perception.map((item, idx) => {
              const hasSuspected = item.observations.some((o) => o.incident_suspected);
              const active = idx === selectedIdx;
              return (
                <button
                  key={`${item.junction_id}-${idx}`}
                  type="button"
                  onClick={() => setSelectedIdx(idx)}
                  className={`w-full rounded-lg border p-3 text-left transition ${
                    active
                      ? 'border-sky-500/60 bg-sky-500/10'
                      : 'border-slate-800 bg-slate-900/70 hover:border-slate-700'
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-slate-100">
                      Junction {item.junction_id}
                    </span>
                    <span className="rounded border border-slate-700 bg-slate-950 px-1.5 py-0.5 font-mono text-[10px] uppercase text-slate-300">
                      {item.source}
                    </span>
                  </div>
                  <div className="mt-1 flex items-center justify-between text-xs text-slate-400">
                    <span>Duration: {item.duration_s}s</span>
                    <span>{item.observations.length} window(s)</span>
                  </div>
                  {hasSuspected ? (
                    <div className="mt-2 inline-flex items-center gap-1 rounded bg-rose-500/15 px-2 py-0.5 text-[11px] font-medium text-rose-300">
                      <AlertTriangle className="h-3 w-3" />
                      Incident Suspected
                    </div>
                  ) : null}
                </button>
              );
            })}
          </aside>

          {/* Feed Details & Video Placeholder */}
          {selected ? (
            <section className="space-y-4">
              <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
                <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h3 className="text-base font-semibold text-slate-100">
                      Junction {selected.junction_id} — Prerecorded Feed
                    </h3>
                    <p className="text-xs text-slate-400">
                      Source: <span className="font-mono">{selected.source}</span> · Clip Duration:{' '}
                      <span className="font-mono">{selected.duration_s}s</span>
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="rounded border border-slate-700 bg-slate-950 px-2 py-0.5 text-xs text-slate-300">
                      PRERECORDED CLIP
                    </span>
                    {isMock ? (
                      <span className="rounded border border-amber-500/40 bg-amber-500/10 px-2 py-0.5 text-xs font-medium text-amber-300">
                        MOCK FIXTURE
                      </span>
                    ) : null}
                  </div>
                </div>

                {videoUrl ? (
                  <div className="overflow-hidden rounded-lg border border-slate-800 bg-black">
                    <video controls className="aspect-video w-full" src={videoUrl}>
                      Your browser does not support video playback.
                    </video>
                  </div>
                ) : (
                  <div
                    className="flex aspect-video flex-col items-center justify-center rounded-lg border border-dashed border-slate-700 bg-slate-950 p-6 text-center"
                    data-testid="video-unavailable-placeholder"
                  >
                    <CameraOff className="h-9 w-9 text-slate-500" />
                    <div className="mt-2 text-sm font-medium text-slate-200">
                      Annotated Video Unavailable
                    </div>
                    <p className="mt-1 max-w-md text-xs text-slate-400">
                      No `annotated_video_url` was provided for this prerecorded observation.
                      Metrics below are read directly from the perception JSON output.
                    </p>
                    {selected.annotated_video_path ? (
                      <p className="mt-2 font-mono text-[11px] text-slate-500">
                        Local path: {selected.annotated_video_path}
                      </p>
                    ) : null}
                  </div>
                )}

                {selected.warnings.length > 0 ? (
                  <div className="mt-3 rounded-lg border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-200">
                    <div className="mb-1 flex items-center gap-1.5 font-semibold">
                      <ShieldAlert className="h-3.5 w-3.5" />
                      Perception Warnings
                    </div>
                    <ul className="list-inside list-disc space-y-0.5">
                      {selected.warnings.map((w, i) => (
                        <li key={i}>{w}</li>
                      ))}
                    </ul>
                  </div>
                ) : null}
              </div>

              {/* Observation Windows */}
              <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
                <h4 className="mb-3 text-sm font-semibold text-slate-100">
                  Observation Windows ({selected.observations.length})
                </h4>
                {selected.observations.length === 0 ? (
                  <p className="text-xs text-slate-500">No observation windows recorded.</p>
                ) : (
                  <div className="space-y-3">
                    {selected.observations.map((obs, idx) => (
                      <div
                        key={idx}
                        className="rounded-lg border border-slate-800 bg-slate-950/70 p-3 text-xs"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-mono font-semibold text-slate-200">
                            t = {obs.timestamp_s}s (window {obs.window_s}s)
                          </span>
                          {obs.incident_suspected ? (
                            <span className="inline-flex items-center gap-1 rounded border border-rose-500/40 bg-rose-500/15 px-2 py-0.5 font-medium text-rose-200">
                              <AlertTriangle className="h-3 w-3" />
                              Incident Suspected: {obs.incident_reason ?? 'unspecified'}
                            </span>
                          ) : (
                            <span className="rounded border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 text-emerald-300">
                              No incident suspected
                            </span>
                          )}
                        </div>

                        <dl className="mt-2.5 grid grid-cols-2 gap-2 sm:grid-cols-4">
                          <div className="rounded bg-slate-900 p-2">
                            <dt className="text-slate-500">Vehicle Count</dt>
                            <dd className="font-mono text-sm font-semibold text-slate-100">
                              {formatNullableNumber(obs.vehicle_count)}
                            </dd>
                          </div>
                          <div className="rounded bg-slate-900 p-2">
                            <dt className="text-slate-500">Stationary</dt>
                            <dd className="font-mono text-sm font-semibold text-slate-100">
                              {formatNullableNumber(obs.stationary_vehicles)}
                            </dd>
                          </div>
                          <div className="rounded bg-slate-900 p-2">
                            <dt className="text-slate-500">Incoming Flow</dt>
                            <dd className="font-mono text-sm font-semibold text-slate-100">
                              {formatNullableNumber(obs.incoming_vehicles_per_min, 'v/m', 1)}
                            </dd>
                          </div>
                          <div className="rounded bg-slate-900 p-2">
                            <dt className="text-slate-500">Outgoing Flow</dt>
                            <dd className="font-mono text-sm font-semibold text-slate-100">
                              {formatNullableNumber(obs.outgoing_vehicles_per_min, 'v/m', 1)}
                            </dd>
                          </div>
                        </dl>

                        {obs.directional_flows.length > 0 ? (
                          <div className="mt-2.5 flex flex-wrap gap-2">
                            {obs.directional_flows.map((df) => (
                              <span
                                key={df.edge_id}
                                className="rounded border border-slate-800 bg-slate-900 px-2 py-1 font-mono text-[11px] text-slate-300"
                              >
                                {df.edge_id}: {formatNullableNumber(df.vehicles_per_min, 'veh/min', 1)}
                              </span>
                            ))}
                          </div>
                        ) : (
                          <p className="mt-2 text-[11px] text-slate-500">
                            Directional flows unavailable for this observation window.
                          </p>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </section>
          ) : null}
        </div>
      )}
    </div>
  );
}
