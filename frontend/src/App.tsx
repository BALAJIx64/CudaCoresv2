import { BrowserRouter, NavLink, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { SimulationPage } from "./pages/SimulationPage";
import { AgentsPage } from "./pages/AgentsPage";
import { AnalyticsPage } from "./pages/AnalyticsPage";
import { useSimHeaderStatus } from "./simulation/simStatusStore";
import { HomePage } from "./pages/HomePage";

export function App() {
  return <BrowserRouter><AppContent /></BrowserRouter>;
}

function AppContent() {
  const status = useSimHeaderStatus();
  const simulation = useLocation().pathname === "/simulation";

  const simStateLabel = !status.running
    ? "READY"
    : status.paused
    ? "PAUSED"
    : "RUNNING";
  const simStateStyle = !status.running
    ? "bg-slate-800 text-slate-300 border-slate-700"
    : status.paused
    ? "bg-amber-500/15 text-amber-300 border-amber-500/40"
    : "bg-emerald-500/15 text-emerald-300 border-emerald-500/40";

  return (
      <div className="h-screen w-screen flex flex-col overflow-hidden bg-[#090d16] text-slate-100 select-none">
        {/* Fixed 56px Operations Header */}
        {simulation && <header className="h-14 shrink-0 flex items-center justify-between px-5 bg-[#0b111e] border-b border-slate-800/90 z-30">
          <div className="flex items-center gap-6">
            <div className="flex items-center gap-2.5">
              <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-cyan-500/25 to-blue-600/25 border border-cyan-400/40 flex items-center justify-center shadow-inner">
                <svg className="w-4 h-4 text-cyan-400" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                  <path d="M12 2L2 7l10 5 10-5-10-5z" />
                  <path d="M2 17l10 5 10-5" />
                  <path d="M2 12l10 5 10-5" />
                </svg>
              </div>
              <div className="leading-tight">
                <div className="font-semibold tracking-tight text-sm text-slate-100">
                  BRAIN <span className="text-cyan-400 font-normal">V2</span>
                </div>
                <div className="text-[10px] text-slate-400 tracking-wide">
                  Urban Traffic Operations
                </div>
              </div>
            </div>

            <nav className="flex items-center gap-1 bg-slate-900/80 p-1 rounded-lg border border-slate-800">
              {[
                { to: "/simulation", label: "Simulation" },
                { to: "/agents", label: "Agents" },
                { to: "/analytics", label: "Analytics" },
              ].map((item) => (
                <NavLink
                  key={item.to}
                  to={item.to}
                  className={({ isActive }) =>
                    `px-3.5 py-1.5 rounded-md text-xs font-medium transition-colors ${
                      isActive
                        ? "bg-cyan-500/20 text-cyan-300 border border-cyan-500/40 shadow-sm"
                        : "text-slate-400 hover:text-slate-100 hover:bg-slate-800/60 border border-transparent"
                    }`
                  }
                >
                  {item.label}
                </NavLink>
              ))}
            </nav>
          </div>

          <div className="flex items-center gap-2.5 text-xs">
            <div className="hidden md:flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-slate-900 border border-slate-800 font-mono text-[11px] text-slate-300">
              <span className="text-slate-500">SIM TIME</span>
              <span className="text-slate-100 font-semibold">{status.simTimeS.toFixed(1)}s</span>
            </div>

            <div className={`px-2.5 py-1 rounded-md border text-[11px] font-semibold tracking-wide ${simStateStyle}`}>
              {simStateLabel}
            </div>

            <div
              className={`hidden sm:block px-2.5 py-1 rounded-md border text-[11px] font-semibold ${
                status.mode === "AI_INJECTOR"
                  ? "bg-violet-500/15 text-violet-300 border-violet-500/40"
                  : "bg-slate-800/90 text-slate-200 border-slate-700"
              }`}
            >
              {status.mode}
            </div>

            <div className="flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-slate-900 border border-slate-800 text-[11px]">
              <span
                className={`w-2 h-2 rounded-full ${
                  status.connected ? "bg-emerald-400 shadow-[0_0_6px_#34d399]" : "bg-rose-500"
                }`}
              />
              <span className="text-slate-300">{status.connected ? "SUMO Live" : "Offline"}</span>
            </div>
          </div>
        </header>}

        <main className="flex-1 min-h-0 w-full relative overflow-hidden">
          <Routes>
            <Route path="/" element={<HomePage />} />
            <Route path="/simulation" element={<SimulationPage />} />
            <Route path="/agents" element={<AgentsPage />} />
            <Route path="/analytics" element={<AnalyticsPage />} />
            <Route path="*" element={<Navigate to="/simulation" replace />} />
          </Routes>
        </main>
      </div>
  );
}

export default App;
