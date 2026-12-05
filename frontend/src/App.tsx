import { useEffect, useState } from "react";
import { BrowserRouter, NavLink, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { SimulationPage } from "./pages/SimulationPage";
import { AgentsPage } from "./pages/AgentsPage";
import { AnalyticsPage } from "./pages/AnalyticsPage";
import { useSimHeaderStatus } from "./simulation/simStatusStore";
import { HomePage } from "./pages/HomePage";
import "./controls/simulation-cyber.css";

export function App() {
  return <BrowserRouter><AppContent /></BrowserRouter>;
}

function AppContent() {
  const status = useSimHeaderStatus();
  const simulation = useLocation().pathname === "/simulation";
  const [theme, setTheme] = useState<"dark" | "light">(() =>
    localStorage.getItem("brain-cyber-theme") === "light" ? "light" : "dark"
  );

  useEffect(() => {
    const sync = () => {
      setTheme(localStorage.getItem("brain-cyber-theme") === "light" ? "light" : "dark");
    };
    window.addEventListener("storage", sync);
    window.addEventListener("atlas-theme-change", sync);
    return () => {
      window.removeEventListener("storage", sync);
      window.removeEventListener("atlas-theme-change", sync);
    };
  }, [simulation]);

  const toggleTheme = () => {
    const next = theme === "dark" ? "light" : "dark";
    localStorage.setItem("brain-cyber-theme", next);
    setTheme(next);
    window.dispatchEvent(new Event("atlas-theme-change"));
  };

  const simStateLabel = !status.running
    ? "READY"
    : status.paused
    ? "PAUSED"
    : "RUNNING";
  const simStateStyle = !status.running
    ? "sim-pill"
    : status.paused
    ? "bg-amber-500/15 text-amber-400 border-amber-500/40"
    : "bg-emerald-500/15 text-emerald-400 border-emerald-500/40";

  return (
    <div
      className="atlas-app-shell h-screen w-screen flex flex-col overflow-hidden select-none"
      data-theme={theme}
    >
      {/* Compact Cyber Serif Operations Header on /simulation */}
      {simulation && (
        <header className="sim-header h-14 shrink-0 flex items-center justify-between px-4 lg:px-6 z-30 gap-3">
          <div className="flex items-center gap-5 lg:gap-7 min-w-0">
            <NavLink to="/" className="flex items-baseline gap-2.5 shrink-0 no-underline">
              <span className="sim-serif text-2xl font-normal tracking-tight">
                A.T.L.A.S<span className="text-emerald-500">.</span>
              </span>
              <span className="hidden xl:inline sim-meta text-[9px] uppercase sim-muted-text">
                Urban Operations
              </span>
            </NavLink>

            <nav className="flex items-center gap-3 lg:gap-5" aria-label="Simulation navigation">
              {[
                { to: "/", label: "Home" },
                { to: "/simulation", label: "Simulation" },
                { to: "/agents", label: "Intelligence" },
                { to: "/analytics", label: "Analytics" },
              ].map((item) => (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={item.to === "/"}
                  className={({ isActive }) =>
                    `sim-nav-link px-1 py-2 text-xs font-medium whitespace-nowrap ${isActive ? "active" : ""}`
                  }
                >
                  {item.label}
                </NavLink>
              ))}
            </nav>
          </div>

          <div className="flex items-center gap-2 text-xs shrink-0">
            <div className="sim-pill hidden md:flex items-center gap-1.5 px-2.5 py-1 rounded-full font-mono text-[11px]">
              <span className="sim-meta text-[9px] sim-muted-text uppercase">SIM</span>
              <span className="font-semibold tabular-nums">{status.simTimeS.toFixed(1)}s</span>
            </div>

            <div className={`px-2.5 py-1 rounded-full border text-[10px] font-semibold sim-meta ${simStateStyle}`}>
              {simStateLabel}
            </div>

            <div
              className={`hidden sm:block px-2.5 py-1 rounded-full border text-[10px] font-semibold sim-meta ${
                status.mode === "AI_INJECTOR"
                  ? "bg-emerald-500/15 text-emerald-400 border-emerald-500/40"
                  : "sim-pill"
              }`}
            >
              {status.mode}
            </div>

            <div className="sim-pill flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px]">
              <span
                className={`w-2 h-2 rounded-full ${
                  status.connected ? "bg-emerald-500" : "bg-rose-500"
                }`}
              />
              <span className="sim-muted-text whitespace-nowrap">
                {status.connected ? "SUMO Live" : "Offline"}
              </span>
            </div>

            <button
              type="button"
              onClick={toggleTheme}
              aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} theme`}
              className="sim-control-btn px-2.5 py-1 rounded-full text-[11px] font-medium whitespace-nowrap"
            >
              {theme === "dark" ? "Light" : "Midnight"} <span aria-hidden="true">◐</span>
            </button>
          </div>
        </header>
      )}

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
