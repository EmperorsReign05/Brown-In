import { wakeApi } from './wakeApi';
import { useDemoHeartbeat } from './useDemoHeartbeat';
import { Icon } from './Icon';
import { useEffect, useRef, useState } from 'react';
import './ReviewerTour.css';
import { ProductHeader } from './ProductHeader';
import { RotatingDispatch } from './RotatingDispatch';

type Props = { apiBase: string; finish: () => void; fullTour: () => void; openConsole: () => void; openDivision: () => void };
type Result = Record<string, any>;
const steps = [
  ['Can these homes help enough?', 'One part of the neighbourhood power line, called Phase A, needs 11.6 kW of relief. Relief is the power homes stop drawing from the line when they switch appliances to their batteries.', 'Check the request'],
  ['Try a smaller request', 'Ask for 3 kW in a separate trial. The utility still needs a response to the original shortage.', 'Propose 3 kW'],
  ['Switch appliances to battery power', 'Approve the plan and see how much less power these homes draw from the line over 15 simulated minutes.', 'Approve and run 15 minutes'],
  ['See what happens when a device fails', 'A gateway is the device that communicates with BrownIn. Simulate one losing contact, then check how much help remains.', 'Simulate gateway loss'],
  ['Recharge without adding to the strain', 'Stop the trial and compare charging all at once with charging only when the line has room.', 'Close the event'],
  ['What if it turns cloudy?', 'Compare sunny and cloudy charging for homes with and without panels. Then see what happens if another shortage arrives after an hour.', 'Compare recovery strategies'],
  ['Check whether the results repeat', 'Run the same simulated actions again and check whether they produce the same results.', 'Verify replay'],
] as const;

const format = (value: number) => value.toLocaleString('en-IN', {maximumFractionDigits: 2});

const stages = ['Assess the shortage', 'Run the event', 'Recover and verify'];

export function ReviewerTour({apiBase, finish, fullTour, openConsole, openDivision}: Props) {
  const [results, setResults] = useState<Result[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [solar, setSolar] = useState<Result | null>(null);
  const [solarUnavailable, setSolarUnavailable] = useState(false);
  const [retryStep, setRetryStep] = useState(false);
  const session = useRef('');
  useDemoHeartbeat(apiBase, session);
  const heading = useRef<HTMLHeadingElement>(null);
  const index = results.length;
  const complete = index === steps.length;
  const stage = index >= 4 ? 2 : index >= 2 ? 1 : 0;
  useEffect(() => {
    heading.current?.focus();
    window.scrollTo(0,0);
  }, [index]);

  async function request(path: string, body?: object, useSession = true) {
    if (path === '/demo/session') await wakeApi(apiBase);
    const response = await fetch(apiBase + path, {
      cache: 'no-store',
      method: body ? 'POST' : 'GET',
      headers: {'Content-Type':'application/json', ...(useSession && session.current ? {'X-BrownIn-Session':session.current} : {})},
      body: body ? JSON.stringify(body) : undefined,
      signal: AbortSignal.timeout(60000),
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
        else if (index === 5) {
          const [second, solarResult] = await Promise.allSettled([
            post('second-shortage', {slots:4, additional_shortage_kw:5}),
            post('solar-schedule', {
              surplus_kw: Array.from({length:16}, (_, slot) => slot >= 4 && slot < 12 ? 2 : 0),
              window_start:4, rooftop_surplus_kw:.15, cloudy_fraction:.25,
            }),
          ]);
          if (second.status === 'rejected') throw second.reason;
          result = second.value;
          setSolar(solarResult.status === 'fulfilled' ? solarResult.value : null);
          setSolarUnavailable(solarResult.status === 'rejected');
        } else result = await post('verify-replay');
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
    setSolar(null);
    setSolarUnavailable(false);
  }

  const [refusal, plan, first, fault, closed, second, replay] = results;
  const outcomes = [
    refusal && <><strong>Request refused.</strong> {refusal.eligible_homes} eligible homes offer {format(refusal.safely_eligible_kw)} kW. The remaining gap is <strong>{format(refusal.deficit_kw-refusal.safely_eligible_kw)} kW</strong>.</>,
    plan && <>{plan.recruited_homes} homes proposed for <strong>{format(plan.expected_relief_kw)} kW</strong>, including a planning margin.</>,
    first && <>First interval delivered <strong>{format(first.delivery.interval_kw[0])} kW</strong> on Phase A.</>,
    fault && <><strong>One gateway dropped out.</strong> The homes still reduced demand by <strong>{format(fault.delivery.interval_kw[1])} kW</strong>. The trial covered {fault.delivery.covered_minutes} of 30 minutes.</>,
    closed && <>Phase A peaked at <strong>{format(closed.rebound.policies.feeder_aware.phase_peaks_kw.A)} kW</strong> with controlled charging versus {format(closed.rebound.policies.immediate.phase_peaks_kw.A)} kW with immediate charging. {closed.rebound.policies.feeder_aware.phase_peaks_kw.A > closed.rebound.limits_kw.A ? 'The utility still needed to cover the overload.' : 'Charging stayed within the line limit.'}</>,
    second && <>For the {format(second.target_kw)} kW request, the remaining gap is <strong>{format(second.policies[0].second_shortfall_kw)} kW</strong> after immediate charging and <strong>{format(second.policies[1].second_shortfall_kw)} kW</strong> after constrained charging.</>,
    replay && <>{replay.matched ? 'Repeating the same simulated actions produced the same results.' : 'Replay differed. Review the event before relying on its results.'}</>,
  ];

  const weatherCases = solar?.scenarios.filter((row: Result) => ['Sunny', 'Cloudy'].includes(row.weather));

  return <div className="review-flow">
    <ProductHeader home={finish} current="Quick walkthrough">
      <button className="product-link" onClick={fullTour}>Full walkthrough</button>
    </ProductHeader>
    <main className="review-page review-layout">
    <aside className="review-context" aria-label="Walkthrough stages">
      <p className="surface-label">Isolated simulation</p>
      <h2>Feeder F-12</h2>
      <p>Phase A · 11.6 kW initial shortage</p>
      <ol>{stages.map((name, i) => <li key={name} aria-current={!complete && i === stage ? 'step' : undefined} data-complete={complete || i < stage}>{name}</li>)}</ol>
    </aside>
    <section aria-labelledby="review-title">
      <p className="review-step-label">{complete ? 'Walkthrough complete' : `Step ${index + 1} of ${steps.length} · ${stages[stage]}`}</p>
      <progress value={index} max={steps.length} aria-label="Review progress" />
      <h1 id="review-title" ref={heading} tabIndex={-1}>{complete ? 'What happened on Phase A?' : steps[index][0]}</h1>
      {index > 0 && !complete && <div className="review-result" role="status"><span>Previous result</span>{outcomes[index-1]}</div>}
      {!complete && <p>{steps[index][1]}</p>}
      {index === 6 && <div className="review-solar">
        <h2>Sunny vs cloudy recharge</h2>
        {weatherCases ? <>
          <p>Clouds reduce both rooftop and grid solar in this simulation. Grid imports below include any assumed grid solar. Battery debt is the energy still needed after four hours.</p>
          <div className="review-summary">
            {weatherCases.map((row: Result) => <div key={row.weather}>
              <h3>{row.weather}</h3>
              {row.groups.map((group: Result) => <p key={String(group.rooftop)}>
                <strong>{group.rooftop ? 'With panels' : 'Without panels'} ({group.homes} homes)</strong><br/>
                {format(group.rooftop_kwh)} kWh rooftop · {format(group.grid_kwh)} kWh grid
                {' '}({format(group.grid_solar_kwh)} kWh from assumed grid solar) · {format(group.remaining_kwh)} kWh still owed
              </p>)}
            </div>)}
          </div>
          <p className="review-note">The model assigns panels to alternating trial participants. The sunny window starts one hour after reconnection and lasts two hours. Cloudy supply is 25% of sunny supply.</p>
        </> : solarUnavailable && <p role="status">Solar results are temporarily unavailable. You can continue the review.</p>}
      </div>}
      {complete && <dl className="review-summary">
        <div><dt>Safety</dt><dd>{outcomes[0]}</dd></div>
        <div><dt>Reliability</dt><dd>{outcomes[3]}</dd></div>
        <div><dt>Recovery</dt><dd>{outcomes[4]}</dd></div>
        <div><dt>Replay</dt><dd>{outcomes[6]}</dd></div>
      </dl>}
      {complete && <p>Would a utility save more with BrownIn than with a simple timer? Compare both on the same equipment in the division study.</p>}
      {error && <p role="alert">{error}</p>}
      <div className="review-actions">
        {complete && <button className="primary" onClick={openDivision}>Explore the business case <Icon name="right" /></button>}
        {complete && <button onClick={openConsole}>Open Operations <Icon name="right" /></button>}
        <button className={complete ? 'product-link' : 'primary'} disabled={busy} onClick={complete || (error && !retryStep) ? reset : run}>
          {busy ? 'Running simulation…' : complete || (error && !retryStep) ? 'Start a fresh review' : error ? 'Retry connection' : steps[index][2]}
        </button>
      </div>
      {index > 1 && <details><summary>Review earlier results</summary>
        <ol>{outcomes.slice(0,complete ? 6 : index-1).map((item,i) => <li key={i}>{item}</li>)}</ol>
      </details>}
      {complete && <details>
        <summary>Try rotating dispatch with and without utility support</summary>
        <p>This separate feeder simulation tests whether rotating groups can meet a one-hour recovery deadline.</p>
        <RotatingDispatch request={request} />
      </details>}
      {complete && <p className="review-note">Operations opens a separate workspace. These walkthrough events stay in this temporary session.</p>}
    </section>
    </main>
  </div>;
}
