import { Link } from "react-router-dom";
import { Dashboard } from "../agents/console";
const nodes = [
  ["Perception", 25, 27], ["Incident", 48, 15], ["Prediction", 75, 27], ["Routing", 85, 51],
  ["Emergency", 69, 77], ["Signal", 39, 84], ["Safety", 18, 62], ["Coordinator", 51, 50],
] as const;
const colors = ["#38bdf8","#fbbf24","#c084fc","#60a5fa","#fb7185","#2dd4bf","#a3e635","#818cf8"];

export function HomePage() {
  return <Dashboard>
    <div className="editorial-home">
      <section className="editorial-hero">
        <div className="editorial-hero-copy">
          <p className="editorial-kicker">A.T.L.A.S · INTELLIGENT URBAN MOBILITY</p>
          <h1>Beyond traffic.<br/><em>Towards intelligence.</em></h1>
          <p className="editorial-description">Eight specialized agents. One connected city. A.T.L.A.S observes, predicts and coordinates urban traffic in real time.</p>
          <div className="editorial-actions"><Link className="editorial-primary" to="/simulation">Launch simulation <span>↗</span></Link>
            <Link className="editorial-secondary" to="/agents">Explore intelligence <span>↗</span></Link></div>
        </div>
        <div className="atlas-network" role="img" aria-label="Illustration of eight specialized agents connected to a coordinator">
          <svg viewBox="0 0 100 100" aria-hidden="true">
            {nodes.slice(0,7).map(([name,x,y],i)=>(
              <g key={name}>
                <line x1={x} y1={y} x2={nodes[7][1]} y2={nodes[7][2]} stroke={colors[i]} strokeOpacity=".26" strokeWidth=".22"/>
                <circle r=".55" fill={colors[i]} opacity=".55" className="atlas-particle">
                  <animateMotion dur={`${3.2 + i * 0.35}s`} repeatCount="indefinite" path={`M${x},${y} L${nodes[7][1]},${nodes[7][2]}`} />
                </circle>
              </g>
            ))}
            {nodes.map(([name,x,y],i)=><g key={name}><circle cx={x} cy={y} r="2.0" fill={colors[i]}/><circle cx={x} cy={y} r="3.6" fill="none" stroke={colors[i]} strokeOpacity=".2" strokeWidth=".22"/><text x={x} y={y+7} textAnchor="middle" fill="#dedede" fontSize="2.5">{name}</text></g>)}
          </svg><span>ILLUSTRATIVE AGENT NETWORK</span>
        </div>
      </section>
      <section className="editorial-introduction"><div><p className="urban-eyebrow">A MORE CONNECTED WAY FORWARD</p>
        <h2>Understanding the city<br/><em>as a whole.</em></h2></div>
        <div><p>Traffic is a shared system. A.T.L.A.S brings observations, short-horizon prediction and collaborative decisions together in a simulated city.</p>
          <Link className="editorial-text-link" to="/analytics">Explore the data <span>↗</span></Link></div></section>
      <section className="editorial-pillars"><article><span>Observe</span><h3>A living picture.</h3><p>A shared world model brings roads, vehicles and junctions into view.</p></article>
        <article><span>Anticipate</span><h3>Look a little further.</h3><p>Traffic forecasts help agents assess what may happen next.</p></article>
        <article><span>Coordinate</span><h3>Decisions with care.</h3><p>Safety checks and human approval shape how interventions move forward.</p></article></section>
      <footer className="editorial-footer"><span>A.T.L.A.S</span><p>Observe. Anticipate. Coordinate. Adapt. · Developed by CudaCores</p><Link to="/simulation">Enter the simulation ↗</Link></footer>
    </div>
  </Dashboard>;
}
