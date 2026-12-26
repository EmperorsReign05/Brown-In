import { useEffect, useState } from 'react';
import './Landing.css';

type Props = { openConsole: () => void; startTour: () => void; openEvidence: () => void };

function Mark() { return <span className="landing-mark" aria-hidden="true"><i/><i/><i/><i/></span>; }
function NetworkArt() {
  return <div className="hero-visual" aria-label="Illustration of a neighbourhood connected to a shared electricity feeder">
    <div className="visual-top"><span><i/> NEIGHBOURHOOD NETWORK</span><span>SIMULATED VIEW</span></div>
    <svg viewBox="0 0 650 395" role="img" aria-label="Households and batteries connected to a local feeder">
      <defs><pattern id="grid" width="28" height="28" patternUnits="userSpaceOnUse"><path d="M 28 0 L 0 0 0 28" fill="none" stroke="#dbe9df" strokeWidth="1"/></pattern></defs>
      <rect width="650" height="395" fill="url(#grid)"/>
      <path d="M 80 205 H 560 M 160 205 V 139 M 325 205 V 139 M 490 205 V 139 M 215 205 V 281 M 435 205 V 281" fill="none" stroke="#b7d0bf" strokeWidth="3" strokeDasharray="5 6"/>
      <path d="M 160 205 H 490" fill="none" stroke="#329b6d" strokeWidth="4" strokeLinecap="round"/>
      {[160,325,490].map(x=><g key={x} transform={`translate(${x-48} 55)`}><rect width="96" height="84" rx="15" fill="#fff" stroke="#d7e8dd"/><path d="M25 43 L48 24 L71 43 M31 40 V62 H65 V40 M44 62 V49 H53 V62" fill="none" stroke="#175e46" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round"/><circle cx="77" cy="16" r="5" fill="#75c78f"/></g>)}
      <g transform="translate(165 281)"><rect width="100" height="66" rx="14" fill="#fff" stroke="#d7e8dd"/><rect x="25" y="19" width="43" height="28" rx="4" fill="#e8f4eb" stroke="#175e46" strokeWidth="2"/><path d="M68 28h5v10h-5 M36 25v16 M43 25v16 M50 25v16" stroke="#175e46" strokeWidth="2"/><circle cx="82" cy="15" r="5" fill="#e8b343"/></g>
      <g transform="translate(385 281)"><rect width="100" height="66" rx="14" fill="#fff" stroke="#d7e8dd"/><path d="M31 45h39M37 45V25h27v20M42 30h6m5 0h6m-17 6h6m5 0h6" fill="none" stroke="#175e46" strokeWidth="2.5" strokeLinecap="round"/><circle cx="82" cy="15" r="5" fill="#75c78f"/></g>
      {[160,325,490].map(x=><circle key={x} cx={x} cy="205" r="7" fill="#fff" stroke="#278c60" strokeWidth="3"/>)}
      <circle cx="80" cy="205" r="12" fill="#0e5d45"/><path d="M76 205h8M80 201v8" stroke="white" strokeWidth="2"/>
      <circle cx="560" cy="205" r="12" fill="#0e5d45"/><path d="M555 205h10" stroke="white" strokeWidth="2"/>
    </svg>
    <div className="visual-note"><span className="visual-note-icon">↗</span><div><strong>Small actions, shared relief.</strong><span>Explore how local flexibility could support a feeder.</span></div><span className="visual-sim">[SIM]</span></div>
  </div>;
}

type EvidenceRow = { scenario: string; policy: string; mean_second_gap_kwh: number; failed_to_cover: number; runs: number; mean_reserve_violations: number };
function EvidencePreview({openEvidence}: {openEvidence: () => void}) {
  const [rows, setRows] = useState<EvidenceRow[] | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const controller=new AbortController();
    const base=import.meta.env.VITE_API_BASE_URL || import.meta.env.VITE_API_URL || 'http://localhost:8000';
    fetch(`${base}/evidence/two-event-matrix`, {signal:controller.signal}).then(response => { if (!response.ok) throw new Error('Unavailable'); return response.json(); })
      .then(data => { if (!Array.isArray(data.summaries)) throw new Error('Unavailable'); const selected=data.summaries.filter((row: EvidenceRow) => row.scenario === 'reference' && ['baseline','naive','brownin'].includes(row.policy)); if (selected.length!==3 || selected.some((row: EvidenceRow) => !Number.isFinite(row.mean_second_gap_kwh) || !Number.isFinite(row.failed_to_cover) || !Number.isFinite(row.runs))) throw new Error('Unavailable'); setRows(selected); })
      .catch(() => { if (!controller.signal.aborted) setFailed(true); });
    return () => controller.abort();
  }, []);
  return <section className="landing-evidence" aria-labelledby="evidence-heading"><div className="evidence-intro"><span className="section-kicker">A FIRST LOOK AT THE EVIDENCE</span><h2 id="evidence-heading">What happens when<br/><em>the shortage returns?</em></h2><p>In a synthetic two-event experiment, the same seeded homes face another shortage after one hour of recharge. Battery charge carries between events.</p><button className="landing-secondary" onClick={openEvidence}>Explore the full comparison <span>→</span></button></div><div className="evidence-result"><div className="evidence-result-head"><span>REFERENCE SCENARIO</span><span>[SIM] · 5 SEEDS</span></div>{rows ? <><div className="evidence-columns"><span>Response</span><span>Mean gap</span><span>Not covered</span></div>{rows.map(row => <div className="evidence-row" key={row.policy}><strong>{row.policy==='baseline'?'No intervention':row.policy==='naive'?'Naive / immediate':'Reserve-aware'}</strong><span>{row.mean_second_gap_kwh.toFixed(1)} kWh</span><span>{row.failed_to_cover} / {row.runs}</span></div>)}<p>Mean gap is the simulated unmet reduction over the second hour. “Not covered” counts runs with any remaining gap.</p></> : <p role="status">{failed ? 'Results are unavailable while the simulation API is offline. Open the evidence view to retry.' : 'Loading synthetic comparison…'}</p>}<p>These are modelled results, not measured outages or guaranteed performance. The experiment excludes phase constraints, ordinary outage backup and real devices.</p></div></section>;
}

export function Landing({openConsole,startTour,openEvidence}: Props) {
 return <div className="landing">
  <header className="landing-header"><a href="#top" className="landing-brand" aria-label="BrownIn home"><Mark/><span>BrownIn</span></a><nav aria-label="Page navigation"><a href="#how-it-works">How it works</a><a href="#explore">The simulation</a><a href="#trust">Our approach</a></nav><button className="landing-nav-cta" onClick={openConsole}>Open console <span>↗</span></button></header>
  <main id="top"><section className="landing-hero"><div className="hero-copy"><div className="landing-eyebrow"><span/> A NEIGHBOURHOOD ENERGY SIMULATION</div><h1>When the grid is stretched, <em>we can share the load.</em></h1><p>BrownIn explores how willing households with existing batteries could help a local electricity network through a shortfall—while protecting their own backup.</p><div className="landing-actions"><button className="landing-primary" onClick={startTour}>Explore the guided demo <span>↗</span></button><button className="landing-secondary" onClick={openConsole}>Open the console <span>→</span></button></div><div className="hero-footnote"><span>✳</span> A decision-support prototype · Synthetic data, simulated devices</div></div><NetworkArt/></section>
  <section className="landing-context"><div><span className="section-kicker">THE IDEA</span><h2>Backup for one home.<br/><em>Possibility for a neighbourhood.</em></h2></div><div><p>Many homes already have inverter batteries for outages. BrownIn asks a different question: could a small share of that stored energy help ease pressure on a local feeder before an outage?</p><p>Our simulation helps a utility operator explore that question—one household, one phase and one event at a time.</p></div></section>
  <section id="how-it-works" className="landing-process"><div className="section-heading"><div><span className="section-kicker">A SIMPLE FLOW</span><h2>From local pressure<br/>to a considered response.</h2></div><p>Follow the energy and decisions through a simulated event.</p></div><div className="process-grid"><article><span className="step-index">01 / IDENTIFY</span><div className="step-symbol">⌁</div><h3>Find the shortfall</h3><p>Explore a feeder or transformer phase where demand is expected to exceed available supply.</p></article><article><span className="step-index">02 / COORDINATE</span><div className="step-symbol">⌂</div><h3>Check willing homes</h3><p>Estimate which participating homes have enough battery reserve to support their backed appliances.</p></article><article><span className="step-index">03 / RECOVER</span><div className="step-symbol">↻</div><h3>Recharge thoughtfully</h3><p>Compare ways to refill batteries while considering network pressure and assumed solar-surplus windows.</p></article></div></section>
  <section id="explore" className="landing-explore"><div className="explore-copy"><span className="section-kicker">INSIDE THE CONSOLE</span><h2>More than a good idea.<br/><em>A way to test it.</em></h2><p>See what a proposed response could deliver, what remains uncovered and how batteries recover afterwards.</p><button className="landing-primary" onClick={startTour}>Take the walkthrough <span>↗</span></button></div><div className="explore-list"><div><span>01</span><div><h3>Operations</h3><p>Plan an event and follow simulated relief.</p></div><b>↗</b></div><div><span>02</span><div><h3>Households</h3><p>Explore reserve, participation and choice.</p></div><b>↗</b></div><div><span>03</span><div><h3>Audit & evidence</h3><p>Review assumptions, results and replay.</p></div><b>↗</b></div></div></section>
  <EvidencePreview openEvidence={openEvidence}/>
  <section id="trust" className="landing-trust"><span className="trust-icon">✳</span><div><span className="section-kicker">BUILT WITH CARE</span><h2>A simulation, with its limits in view.</h2><p>BrownIn uses synthetic households and emulated devices. Its estimates are not measured grid relief. Real-world operation would require utility approval, verified equipment, independent measurements and physical safety testing.</p></div><button onClick={openEvidence}>Explore the evidence <span>→</span></button></section>
  </main><footer className="landing-footer"><a href="#top" className="landing-brand"><Mark/><span>BrownIn</span></a><p>Exploring a more resilient neighbourhood grid.</p><span>SIMULATION · NO PHYSICAL DEVICES CONNECTED</span></footer>
 </div>;
}
