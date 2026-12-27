import { wakeApi } from './wakeApi';
import { Icon, type IconName } from './Icon';
import { useEffect, useState } from 'react';
import './Landing.css';
import { ProductHeader } from './ProductHeader';

type Props = { openConsole: () => void; startTour: () => void; startReview: () => void; startFailure: () => void; openEvidence: () => void };

type EvidenceRow = { scenario: string; policy: string; mean_second_gap_kwh: number; failed_to_cover: number; runs: number; mean_reserve_violations: number; mean_deadline_misses: number; peak: number | null; limit: number };
function EvidencePreview({openEvidence}: {openEvidence: () => void}) {
  const [rows, setRows] = useState<EvidenceRow[] | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const controller=new AbortController();
    const base=import.meta.env.VITE_API_BASE_URL || import.meta.env.VITE_API_URL || 'http://localhost:8000';
    wakeApi(base)
      .then(() => fetch(`${base}/evidence/two-event-matrix`, {signal:AbortSignal.any([controller.signal, AbortSignal.timeout(60000)])}))
      .then(response => { if (!response.ok) throw new Error('Unavailable'); return response.json(); })
      .then(data => {
        const run = data.runs.find((r: {scenario:string; seed:number}) => r.scenario === 'reference' && r.seed === 42);
        const comparison = ['baseline','naive','brownin'].map(policy => {
          const row = data.summaries.find((r: EvidenceRow) => r.scenario === 'reference' && r.policy === policy);
          const peak = run.policies.find((r: EvidenceRow) => r.policy === policy).recharge_peak_kw;
          if (![row.mean_second_gap_kwh,row.mean_reserve_violations,row.mean_deadline_misses].every(Number.isFinite)
              || (policy !== 'baseline' && !Number.isFinite(peak))) throw new Error('Unavailable');
          return {...row, peak, limit:run.feeder_limit_kw};
        });
        setRows(comparison);
      })
      .catch(() => { if (!controller.signal.aborted) setFailed(true); });
    return () => controller.abort();
  }, []);
  return <section className="landing-evidence" aria-labelledby="evidence-heading">
    <div className="evidence-intro">
      <span className="surface-label">Simulated evidence · 5 seeds</span>
      <h2 id="evidence-heading">What happens when batteries recharge?</h2>
      <p>Homes use their batteries for an hour, recharge for an hour, then face a second shortage. Compare the remaining gap and the cost of slower recovery. BrownIn limits charging to spare capacity, which can delay recovery.</p>
      <button className="product-link" onClick={openEvidence}>Explore the full comparison <Icon name="right" /></button>
    </div>
    <div className="evidence-result">
      {rows ? <>
        <div className="evidence-result-head">RECHARGE PEAK · SEED 42</div>
        <div className="peak-pair">{rows.slice(1).map(row => <div key={row.policy}>
          <span>{row.policy==='naive'?'Immediate recharge':'BrownIn'}</span>
          <strong>{row.peak?.toFixed(1)} kW</strong>
        </div>)}</div>
        <p>Simulated feeder limit: {rows[0].limit} kW. The peak includes other demand.</p>
        <table className="headline-table"><thead><tr><th>Mean across 5 seeds</th><th>Idle</th><th>Naive</th><th>BrownIn</th></tr></thead>
          <tbody>{[
            ['Second-hour gap (kWh)', 'mean_second_gap_kwh'],
            ['Homes below reserve', 'mean_reserve_violations'],
            ['Missed 1-hour deadlines', 'mean_deadline_misses']
          ].map(([label,key]) => <tr key={key}><th>{label}</th>{rows.map(row => <td key={row.policy}>{(row[key as keyof EvidenceRow] as number).toFixed(1)}</td>)}</tr>)}</tbody>
        </table>
        <p>Idle batteries provide no relief. The gap is missed reduction, not household energy lost. Reserve counts refer to the second event. Deadlines are assumed for first-event participants.</p>
      </> : <p role="status">{failed ? 'Comparison unavailable. Open Audit & Limits to retry.' : 'Loading simulated results…'}</p>}
    </div>
  </section>;
}

export function Landing({openConsole, startTour, startReview, startFailure, openEvidence}: Props) {
  return <div className="landing">
    <ProductHeader home={() => window.scrollTo(0, 0)} current="Overview">
      <button className="product-link" onClick={openConsole}>Operations console <Icon name="right" /></button>
    </ProductHeader>
    <main>
      <section className="landing-hero">
        <div>
          <span className="surface-label">Distribution grid simulation</span>
          <h1>Use home batteries to ease local power shortages.</h1>
          <p>When a neighbourhood line is short of power, willing homes can briefly run some appliances on their own batteries. BrownIn helps an operator decide whether enough homes can help and when they can recharge.</p>
          <div className="landing-actions">
            <a className="primary landing-start" href="#walkthroughs" onClick={() => document.getElementById('workspace-routes')?.focus({ preventScroll: true })}>Walkthroughs <Icon name="down" /></a>
            <button className="landing-start" onClick={openConsole}>Open Console <Icon name="right" /></button>
          </div>
        </div>
        <aside className="scenario-preview" aria-labelledby="featured-scenario">
          <div className="scenario-preview-header"><span>Walkthrough scenario</span><span className="surface-label">Simulated</span></div>
          <div className="scenario-preview-body">
            <h2 id="featured-scenario">A shortage on Feeder F-12</h2>
            <dl>
              <div><dt>Reduction needed</dt><dd>11.6 <small>kW</small></dd></div>
              <div><dt>Where it’s needed</dt><dd>Phase A</dd></div>
            </dl>
            <ol>
              <li><strong>Assess</strong><span>See whether eligible homes can cover the shortage.</span></li>
              <li><strong>Run</strong><span>Try a smaller event and see what happens when a device drops out.</span></li>
              <li><strong>Review</strong><span>Compare recharge and see when the service could pay for itself.</span></li>
            </ol>
          </div>
        </aside>
      </section>
      <section id="walkthroughs" className="landing-workspace" aria-labelledby="workspace-routes">
        <h2 tabIndex={-1} id="workspace-routes">Choose a walkthrough</h2>
        <div className="landing-routes">
          {([
            ['quick', 'Quick walkthrough', 'Follow one shortage from the safety decision through recharge and the business case.', 'Start Quick walkthrough', startReview],
            ['guide', 'Full walkthrough', 'Explore Operations, Households, Field Work and Audit with 29 in-console steps.', 'Start full walkthrough', startTour],
            ['failure', 'Failure walkthrough', 'Test how the simulator responds when a device loses contact, readings go stale or a home withdraws consent.', 'Start failure walkthrough', startFailure],
          ] satisfies [IconName, string, string, string, () => void][]).map(([icon, title, description, action, open]) => <article key={title}>
            <span className="landing-route-icon"><Icon name={icon} /></span>
            <h3>{title}</h3>
            <p>{description}</p>
            <button onClick={open}>{action} <Icon name="right" /></button>
          </article>)}
        </div>
      </section>
      <EvidencePreview openEvidence={openEvidence}/>
    </main>
    <footer className="landing-footer">
      <p>BrownIn uses synthetic households and emulated devices. Utility approval, verified equipment and independent field testing are required before deployment.</p>
      <button className="product-link" onClick={openEvidence}>Audit &amp; Limits <Icon name="right" /></button>
    </footer>
  </div>;
}
