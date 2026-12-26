import { useEffect, useRef, useState } from 'react';
import './ReviewerTour.css';

type Props = { apiBase: string; finish: () => void; fullTour: () => void };
type Result = Record<string, any>;
const steps = [
  ['Can Phase A cover 11.6 kW?', 'F-12 needs relief on one transformer phase. Only eligible homes on that phase count.', 'Check the request'],
  ['Try a smaller request', 'A separate 3 kW trial tests what these homes can supply. The original gap still needs a utility response.', 'Propose 3 kW'],
  ['Put the plan to work', 'Approval switches backed appliances to household batteries. The first interval lasts 15 simulated minutes.', 'Approve and run 15 minutes'],
  ['What if a gateway fails?', 'One device loses communication. Watch what happens to relief over the next 15 minutes.', 'Simulate gateway loss'],
  ['Reconnect and recharge', 'Compare immediate charging with charging within spare capacity. Both projections start with the same battery debt.', 'Close the event'],
  ['Another shortage arrives', 'After one hour of projected recharge, the request rises by 5 kW. Compare the remaining gaps over 15 minutes.', 'Compare recovery strategies'],
  ['Can we reproduce it?', 'Replay the recorded actions on a fresh copy of the starting state.', 'Verify replay'],
  ['Would the program pay for itself?', 'Use the trial’s delivered energy and projected recharge. Assume 20 events a year, ₹8 per kWh in credits and ₹50,000 installation over five years.', 'Calculate annual economics'],
] as const;

const format = (value: number) => value.toLocaleString('en-IN', {maximumFractionDigits: 2});

export function ReviewerTour({apiBase, finish, fullTour}: Props) {
  const [results, setResults] = useState<Result[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [retryStep, setRetryStep] = useState(false);
  const session = useRef('');
  const heading = useRef<HTMLHeadingElement>(null);
  const index = results.length;
  const complete = index === steps.length;
  useEffect(() => {
    heading.current?.focus();
    window.scrollTo(0,0);
  }, [index]);

  async function request(path: string, body?: object) {
    const response = await fetch(apiBase + path, {
      cache: 'no-store',
      method: body ? 'POST' : 'GET',
      headers: {'Content-Type':'application/json', ...(session.current ? {'X-BrownIn-Session':session.current} : {})},
      body: body ? JSON.stringify(body) : undefined,
      signal: AbortSignal.timeout(30000),
    });
    if (response.status === 410) throw new Error('This temporary review expired or the server restarted. Start a fresh review.');
    if (response.status === 404 && path === '/demo/session') {
      throw new Error('Isolated demos are unavailable on this server. Open the full walkthrough to explore the console.');
    }
    if (response.status === 503 && path === '/demo/session') {
      throw new Error('All temporary demos are in use. Wait a moment and try again.');
    }
    if (!response.ok) {
      const payload = await response.json().catch(() => null);
      const detail = typeof payload?.detail === 'string' ? ` ${payload.detail}` : '';
      throw new Error(`The API returned HTTP ${response.status}.${detail}`);
    }
    return response.json();
  }

  async function run() {
    setBusy(true);
    setError('');
    try {
      if (!session.current) {
        session.current = (await request('/demo/session', {})).session;
        if (!session.current) throw new Error('A temporary session could not be created.');
      }
      let result;
      if (index < 2) {
        const event = await request('/events', {feeder_id:'F-12', target_phase:'A', forecast_deficit_kw:index ? 3 : 11.6});
        result = await request('/events/' + event.event_id + '/proposal');
        if (result.recommended_action !== (index ? 'dispatch' : 'refuse_unsafe')) {
          throw new Error('The proposed response differs from this example. Inspect the current assumptions in the full console.');
        }
      } else {
        const path = '/events/' + results[1].event_id;
        const post = (action: string, body = {}) => request(path + '/' + action, body);
        if (index === 2) {
          await post('approve');
          result = await post('step');
        } else if (index === 3) {
          const fault = await post('inject-fault', {type:'gateway_loss', count:1});
          result = {...await post('step'), released:fault.count};
        } else if (index === 4) result = await post('close');
        else if (index === 5) result = await post('second-shortage', {slots:4, additional_shortage_kw:5});
        else if (index === 6) result = await post('verify-replay');
        else result = await post('business-case');
      }
      setResults([...results, result]);
    } catch (e) {
      // Retry before a session exists. Once a write may have reached the server,
      // start from clean state so an approval, fault or interval is never repeated.
      setRetryStep(!session.current);
      setError(e instanceof TypeError || (e instanceof DOMException && e.name === 'TimeoutError')
        ? 'The simulation API could not be reached in time. The server may still be starting.'
        : e instanceof Error ? e.message : 'Simulation unavailable.');
    } finally {
      setBusy(false);
    }
  }

  function reset() {
    session.current = '';
    setError('');
    setResults([]);
  }

  const [refusal, plan, first, fault, closed, second, replay, costs] = results;
  const outcomes = [
    refusal && <>Approval blocked. {refusal.eligible_homes} eligible homes offer {format(refusal.safely_eligible_kw)} kW. The remaining gap is <strong>{format(refusal.deficit_kw-refusal.safely_eligible_kw)} kW</strong>.</>,
    plan && <>{plan.recruited_homes} homes proposed for <strong>{format(plan.expected_relief_kw)} kW</strong>, including a planning margin.</>,
    first && <>First interval delivered <strong>{format(first.delivery.interval_kw[0])} kW</strong> on Phase A.</>,
    fault && <>{fault.released} gateway lost. Relief fell to <strong>{format(fault.delivery.interval_kw[1])} kW</strong>. The trial covered {fault.delivery.covered_minutes} of 30 minutes.</>,
    closed && <>Phase A peak during recharge: <strong>{format(closed.rebound.policies.immediate.phase_peaks_kw.A)} kW</strong> immediately versus <strong>{format(closed.rebound.policies.feeder_aware.phase_peaks_kw.A)} kW</strong> with phase limits. The assumed limit is {format(closed.rebound.limits_kw.A)} kW. {closed.rebound.curve[0].baseline_phases_kw.A > closed.rebound.limits_kw.A && "Other demand already exceeds that limit. Charging controls alone cannot clear the overload."}</>,
    second && <>For the {format(second.target_kw)} kW request, the remaining gap is <strong>{format(second.policies[0].second_shortfall_kw)} kW</strong> after immediate charging and <strong>{format(second.policies[1].second_shortfall_kw)} kW</strong> after constrained charging.</>,
    replay && <>{replay.matched ? 'Replay matched the recorded results.' : 'Replay differed. Review the event before relying on its results.'}</>,
    costs && <>Combined annual net: <strong>{costs.cases[1].combined_net < 0 ? "−" : ""}₹{format(Math.abs(costs.cases[1].combined_net))}</strong>. {costs.cases[1].combined_net < 0 ? 'The assumed costs exceed the value of this small trial.' : 'The assumed value covers the costs.'}</>,
  ];

  return <main className="review-page">
    <header><button onClick={finish}>← Project overview</button><button onClick={fullTour}>Full walkthrough</button></header>
    <section>
      <small>Quick walkthrough · F-12 Phase A · Simulation · {complete ? "COMPLETE" : `STEP ${index+1} OF ${steps.length}`}</small>
      <progress value={index} max={steps.length} aria-label="Review progress" />
      <h1 ref={heading} tabIndex={-1}>{complete ? 'What the trial showed' : steps[index][0]}</h1>
      {index > 0 && <div className="review-result" role="status">{outcomes[index-1]}</div>}
      {complete ? <p>The phase trial and the homepage feeder comparison use different scenarios. Hardware and field performance require independent testing.</p> : <p>{steps[index][1]}</p>}
      {error && <p role="alert">{error}</p>}
      <button className="primary" disabled={busy} onClick={complete || (error && !retryStep) ? reset : run}>
        {busy ? 'Running simulation…' : complete || (error && !retryStep) ? 'Start a fresh review' : error ? 'Retry connection' : steps[index][2]}
      </button>
      {complete && <details><summary>Economic assumptions</summary>
        <p>Per delivered kWh: ₹10 utility value and ₹8 household credit. Electricity losses cost ₹8 per kWh and battery wear costs ₹1 per battery kWh. The aggregator receives ₹100 per event and pays ₹5,000 per year for operations and verification, plus installation. Credits and fees cancel in the combined net.</p>
      </details>}
      {index > 1 && <details open={complete}><summary>Review earlier results</summary>
        <ol>{outcomes.slice(0,index-1).map((item,i) => <li key={i}>{item}</li>)}</ol>
      </details>}
      <p className="review-note">Separate temporary demo. The full walkthrough opens your regular console.</p>
    </section>
  </main>;
}
