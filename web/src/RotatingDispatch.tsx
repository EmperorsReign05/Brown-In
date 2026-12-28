import { useState } from 'react';
import './RotatingDispatch.css';

type Interval = {
  quarter: number; homes: number; shortage_kw: number; utility_kw: number;
  delivered_kw: number; gap_kw: number;
};
type EventResult = {
  decision: 'dispatch' | 'abstain'; reason: string | null; full_coverage: boolean;
  participants: number; replacements: number; missed: number; reserve_violations: number;
  intervals: Interval[]; budget_kwh: number; eligible: number;
  recovery: {feeder_kw: number; debt_kwh: number}[];
};
type Comparison = {
  seed: number; feeder_limit_kw: number;
  supported: EventResult[]; unsupported: EventResult[];
  revised: EventResult | null;
};
type Props = {
  request: (path: string) => Promise<Comparison>;
  faultExample?: boolean;
};
const reasons: Record<string, string> = {
  insufficient_recharge_headroom: 'The line has too little spare power to recharge these batteries in an hour.',
  insufficient_rotating_capacity: 'Too few eligible homes remain to cover each interval with a backup margin.',
  cannot_restore_by_deadline: 'The available chargers cannot restore every participating battery within an hour.',
};
const value = (n: number) => n.toFixed(2);

function Outcome({event, limit}: {event: EventResult; limit: number}) {
  const first = event.intervals[0];
  const gap = Math.max(...event.intervals.map(q => q.gap_kw));
  const declined = event.decision === 'abstain';
  const peak = Math.max(...event.recovery.map(q => q.feeder_kw));
  return <div className="rotation-outcome">
    <h4>{first.shortage_kw} kW request · <span className={event.full_coverage ? '' : 'unsafe'}>
      {declined ? 'Declined' : event.full_coverage ? 'Covered' : 'Shortfall'}
    </span></h4>
    <p>Utility {first.utility_kw} kW · Homes asked for {first.shortage_kw - first.utility_kw} kW · {event.eligible} eligible</p>
    {declined ? <p>{reasons[event.reason ?? '']} No homes dispatched.</p> : <>
      <p>{event.participants} participating homes · {event.replacements} replacements · {event.missed} missed deadlines · {event.reserve_violations} reserve breaches</p>
      <p>Recharge peak {value(peak)} / {limit} kW · {value(event.recovery[3].debt_kwh)} kWh still owed</p>
    </>}
    {gap > 0 && <p className="unsafe"><strong>Up to {value(gap)} kW still needs a utility response.</strong></p>}
    {!declined && <details>
      <summary>Check each 15-minute interval</summary>
      <div className="table-wrap"><table>
        <thead><tr><th>Minutes</th><th>Homes</th><th>Relief</th><th>Gap</th></tr></thead>
        <tbody>{event.intervals.map(q => <tr key={q.quarter}>
          <td>{(q.quarter - 1) * 15}–{q.quarter * 15}</td><td>{q.homes}</td>
          <td>{value(q.delivered_kw)} kW</td><td>{value(q.gap_kw)} kW</td>
        </tr>)}</tbody>
      </table></div>
    </details>}
  </div>;
}

export function RotatingDispatch({request, faultExample = false}: Props) {
  const [enrollment, setEnrollment] = useState('0.5');
  const [loss, setLoss] = useState(faultExample ? '0.3' : '0');
  const [data, setData] = useState<Comparison>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  function clear() { setData(undefined); setError(''); }
  const [retried, setRetried] = useState(false);
  async function run(retry = false) {
    if (!retry) clear();
    setError('');
    setBusy(true);
    try {
      setData(await request('/evidence/rotating-dispatch?' + new URLSearchParams({
        enrollment, loss_fraction: loss, seed: '42', retry: String(retry),
      })));
      setRetried(retry);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not run the comparison.');
    } finally {
      setBusy(false);
    }
  }
  return <div className="rotation">
    <p>Test two shortages on a separate simulated feeder with 500 homes. Each request lasts an hour. Homes must replace all the energy they used in the next hour, before the next request. Saved events, charge and credits stay unchanged.</p>
    <div className="rotation-controls">
      <label>Enrolment<select disabled={busy} value={enrollment} onChange={e => { setEnrollment(e.target.value); clear(); }}>
        <option value="0.5">50% · 250 homes</option><option value="0.25">25% · 125 homes</option>
        <option value="0">No homes enrolled</option>
      </select></label>
      <label>Gateway loss after 30 min<select disabled={busy} value={loss} onChange={e => { setLoss(e.target.value); clear(); }}>
        <option value="0">None</option><option value="0.3">30% during first request</option>
      </select></label>
      <button className="primary" disabled={busy} onClick={() => run()}>{busy ? 'Running…' : 'Compare utility support'}</button>
    </div>
    {error && <p role="alert">{error}</p>}
    {data && <>
      <p role="status">Seed {data.seed} · After battery and charging losses, the feeder can replace at most {data.supported[0].budget_kwh.toFixed(2)} kWh of appliance use in one hour. BrownIn checks reserve and recharge before rotating groups every 15 or 30 minutes.</p>
      <div className="rotation-cases">
        <div>
          <h3>With assumed utility support</h3>
          {data.supported.map(event => <Outcome key={event.intervals[0].shortage_kw} event={event} limit={data.feeder_limit_kw}/>)}
          {data.supported[0].full_coverage && data.supported[1].decision === 'abstain' && <>
            {!retried && <button disabled={busy} onClick={() => run(true)}>Test more utility support</button>}
            {retried && (data.revised ? <div className="rotation-retry" role="status">
              <h3>Revised second offer</h3>
              <p>With {value(data.revised.intervals[0].utility_kw - data.supported[1].intervals[0].utility_kw)} kW more utility support, the smaller offer passes. This is the largest passing offer tested in 0.5 kW steps.</p>
              <Outcome event={data.revised} limit={data.feeder_limit_kw}/>
            </div> : <p role="status">No smaller offer passed the same checks.</p>)}
          </>}
        </div>
        <div>
          <h3>Without utility support</h3>
          <p><strong>Both requests declined.</strong> The batteries would need to cover the full shortage. The line cannot recharge them within an hour, so no homes are dispatched.</p>
          {data.unsupported.map(event => <p key={event.intervals[0].shortage_kw}>
            {event.intervals[0].shortage_kw} kW request · <strong>{event.intervals[0].gap_kw} kW uncovered</strong>
          </p>)}
        </div>
      </div>
      <p>Failed gateways stay unavailable for the second request. This is one simulated run. The utility contribution is an assumption that must be confirmed before dispatch.</p>
    </>}
  </div>;
}
