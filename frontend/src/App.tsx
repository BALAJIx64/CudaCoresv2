import { BrowserRouter, Link, Navigate, Route, Routes } from "react-router-dom";
import { SimulationPage } from "./pages/SimulationPage";
import { AgentsPage } from "./pages/AgentsPage";
import { AnalyticsPage } from "./pages/AnalyticsPage";

export function App() {
  return (
    <BrowserRouter>
      <nav style={{ display: "flex", gap: "1rem", padding: "1rem", borderBottom: "1px solid #ccc" }}>
        <Link to="/simulation">Simulation</Link>
        <Link to="/agents">Agents</Link>
        <Link to="/analytics">Analytics</Link>
      </nav>
      <main style={{ padding: "1rem" }}>
        <Routes>
          <Route path="/simulation" element={<SimulationPage />} />
          <Route path="/agents" element={<AgentsPage />} />
          <Route path="/analytics" element={<AnalyticsPage />} />
          <Route path="*" element={<Navigate to="/simulation" replace />} />
        </Routes>
      </main>
    </BrowserRouter>
  );
}

export default App;
