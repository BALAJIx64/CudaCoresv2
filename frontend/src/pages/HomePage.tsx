import { Link } from "react-router-dom";
import { Dashboard } from "../agents/console";
import city from "../agents/assets/city-hero.png";

export function HomePage() {
  return <Dashboard>
    <div className="editorial-home">
      <section className="editorial-hero" style={{backgroundImage: `linear-gradient(90deg, rgba(10,19,31,.72), rgba(10,19,31,.16)), url(${city})`}}>
        <div className="editorial-hero-copy">
          <p className="editorial-kicker">BRAIN · INTELLIGENT URBAN MOBILITY</p>
          <h1>A city that<br/><em>thinks ahead.</em></h1>
          <p className="editorial-description">Eight intelligent agents. One connected city. BRAIN observes, predicts and coordinates traffic in real time.</p>
          <div className="editorial-actions"><Link className="editorial-primary" to="/simulation">Launch simulation <span>↗</span></Link>
            <Link className="editorial-secondary" to="/agents">Explore intelligence <span>↗</span></Link></div>
        </div>
        <div className="editorial-hero-caption">A NEW PERSPECTIVE ON URBAN FLOW</div>
      </section>
      <section className="editorial-introduction"><div><p className="urban-eyebrow">A MORE CONNECTED WAY FORWARD</p>
        <h2>Understanding the city<br/><em>as a whole.</em></h2></div>
        <div><p>Traffic is a shared system. BRAIN brings observations, short-horizon prediction and collaborative decisions together in a simulated city.</p>
          <Link className="editorial-text-link" to="/analytics">Explore the data <span>↗</span></Link></div></section>
      <section className="editorial-pillars"><article><span>Observe</span><h3>A living picture.</h3><p>A shared world model brings roads, vehicles and junctions into view.</p></article>
        <article><span>Anticipate</span><h3>Look a little further.</h3><p>Traffic forecasts help agents assess what may happen next.</p></article>
        <article><span>Coordinate</span><h3>Decisions with care.</h3><p>Safety checks and human approval shape how interventions move forward.</p></article></section>
      <footer className="editorial-footer"><span>brain.</span><p>Intelligence for a city in motion.</p><Link to="/simulation">Enter the simulation ↗</Link></footer>
    </div>
  </Dashboard>;
}
