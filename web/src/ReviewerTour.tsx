import { Icon } from './Icon';
import { useEffect, useRef, useState } from 'react';
import './ReviewerTour.css';
import { ProductHeader } from './ProductHeader';

type Props = { apiBase: string; finish: () => void; fullTour: () => void; openConsole: () => void };
type Result = Record<string, any>;
const steps = [
  ['Can these homes help enough?', 'One part of the neighbourhood power line, called Phase A, needs 11.6 kW of relief. Relief is the power homes stop drawing from the line when they switch appliances to their batteries.', 'Check the request'],
  ['Try a smaller request', 'Ask for 3 kW in a separate trial. The utility still needs a response to the original shortage.', 'Propose 3 kW'],
  ['Switch appliances to battery power', 'Approve the plan and see how much less power these homes draw from the line over 15 simulated minutes.', 'Approve and run 15 minutes'],
  ['See what happens when a device fails', 'A gateway is the device that communicates with BrownIn. Simulate one losing contact, then check how much help remains.', 'Simulate gateway loss'],
  ['Recharge without adding to the strain', 'Stop the trial and compare charging all at once with charging only when the line has room.', 'Close the event'],
  ['What if it turns cloudy?', 'Compare sunny and cloudy charging for homes with and without panels. Then see what happens if another shortage arrives after an hour.', 'Compare recovery strategies'],
  ['Check whether the results repeat', 'Run the same simulated actions again and check whether they produce the same results.', 'Verify replay'],
  ['Could this pay for itself?', 'Compare this small trial with a separate programme that uses existing equipment and shares operating costs.', 'Calculate annual economics'],
] as const;

const format = (value: number) => value.toLocaleString('en-IN', {maximumFractionDigits: 2});

const stages = ['Assess the shortage', 'Run the event', 'Recover and verify', 'Review the business case'];

export function ReviewerTour({apiBase, finish, fullTour, openConsole}: Props) {
  const [results, setResults] = useState<Result[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [solar, setSolar] = useState<Result | null>(null);
  const [solarUnavailable, setSolarUnavailable] = useState(false);
  const [commercial, setCommercial] = useState<Result | null>(null);
  const [commercialError, setCommercialError] = useState('');
  const [commercialLoading, setCommercialLoading] = useState(false);
  const [retryStep, setRetryStep] = useState(false);
  const session = useRef('');
  const heading = useRef<HTMLHeadingElement>(null);
  const index = results.length;
  const complete = index === steps.length;
  const stage = index >= 7 ? 3 : index >= 4 ? 2 : index >= 2 ? 1 : 0;
  useEffect(() => {
    heading.current?.focus();
    window.scrollTo(0,0);
  }, [index]);

  async function request(path: string, body?: object, useSession = true) {
    const response = await fetch(apiBase + path, {
      cache: 'no-store',
      method: body ? 'POST' : 'GET',
      headers: {'Content-Type':'application/json', ...(useSession && session.current ? {'X-BrownIn-Session':session.current} : {})},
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
        } else if (index === 6) result = await post('verify-replay');
        else {
          result = await post('business-case');
          void loadCommercial();
        }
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

  async function loadCommercial() {
    setCommercialLoading(true);
    setCommercialError('');
    try {
      setCommercial(await request('/evidence/commercial-case', undefined, false));
    } catch {
      setCommercialError('Could not load the commercial comparison. Try again.');
    } finally {
      setCommercialLoading(false);
    }
  }

  function reset() {
    session.current = '';
    setError('');
    setResults([]);
    setSolar(null);
    setSolarUnavailable(false);
  }

  const [refusal, plan, first, fault, closed, second, replay, costs] = results;
  const outcomes = [
    refusal && <><strong>Request refused.</strong> {refusal.eligible_homes} eligible homes offer {format(refusal.safely_eligible_kw)} kW. The remaining gap is <strong>{format(refusal.deficit_kw-refusal.safely_eligible_kw)} kW</strong>.</>,
    plan && <>{plan.recruited_homes} homes proposed for <strong>{format(plan.expected_relief_kw)} kW</strong>, including a planning margin.</>,
    first && <>First interval delivered <strong>{format(first.delivery.interval_kw[0])} kW</strong> on Phase A.</>,
    fault && <><strong>Device lost, some help remains.</strong> The homes still reduced demand by <strong>{format(fault.delivery.interval_kw[1])} kW</strong>. The trial covered {fault.delivery.covered_minutes} of 30 minutes.</>,
    closed && <><strong>{closed.rebound.policies.feeder_aware.phase_peaks_kw.A > closed.rebound.limits_kw.A ? 'Slower charging helped, but the line was still overloaded.' : 'Charging stayed within the line limit.'}</strong> Peak demand: <strong>{format(closed.rebound.policies.immediate.phase_peaks_kw.A)} kW</strong> immediately versus <strong>{format(closed.rebound.policies.feeder_aware.phase_peaks_kw.A)} kW</strong> with phase limits. The assumed limit is {format(closed.rebound.limits_kw.A)} kW. {closed.rebound.curve[0].baseline_phases_kw.A > closed.rebound.limits_kw.A && "Other demand already exceeds that limit. Charging controls alone cannot clear the overload."}</>,
    second && <>For the {format(second.target_kw)} kW request, the remaining gap is <strong>{format(second.policies[0].second_shortfall_kw)} kW</strong> after immediate charging and <strong>{format(second.policies[1].second_shortfall_kw)} kW</strong> after constrained charging.</>,
    replay && <>{replay.matched ? 'Repeating the same simulated actions produced the same results.' : 'Replay differed. Review the event before relying on its results.'}</>,
    costs && <>Combined annual net: <strong>{costs.cases[1].combined_net < 0 ? "−" : ""}₹{format(Math.abs(costs.cases[1].combined_net))}</strong>. {costs.cases[1].combined_net < 0 ? 'The assumed costs exceed the value of this small trial.' : 'The assumed value covers the costs.'}</>,
  ];

  const economics = costs?.cases[1];
  const sharedCase = commercial?.cases[0];
  const weatherCases = solar?.scenarios.filter((row: Result) => ['Sunny', 'Cloudy'].includes(row.weather));
  const minimumFee = economics?.events > 0 ? economics.fixed_cost / economics.events : null;
  const maximumFee = economics?.events > 0 ? (economics.utility_benefit - economics.credits) / economics.events : null;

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
      <h1 id="review-title" ref={heading} tabIndex={-1}>{complete ? 'Where BrownIn could pay off' : steps[index][0]}</h1>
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
      {complete && <div className="review-business">
        <p>The proposed service pays households for measured reductions in grid demand and uses compatible equipment already in place. The DISCOM pays an aggregator to run the programme across enough homes to share the operating costs.</p>
        <div className="review-summary">
          <div><h3>Shared-infrastructure programme</h3>
            {sharedCase ? <>
              <p>{sharedCase.all_positive ? 'All three groups gain under the model assumptions.' : 'At least one group loses under the model assumptions.'}</p>
              <ul aria-label="Modelled annual net by group">
                {([['DISCOM', 'utility_net'], ['Aggregator', 'aggregator_net'], ['Households combined', 'household_net']] as const).map(([label, key]) => {
                  const net = sharedCase.annual_net[key];
                  return <li key={key}>{label} <strong>{net < 0 ? '−' : ''}₹{format(Math.abs(net))}/year</strong></li>;
                })}
              </ul>
              <p>Assumes {format(sharedCase.credited_kwh)} kWh paid per event, {sharedCase.assumptions.annual_events} events per year, and ₹{format(sharedCase.minimum_fee * sharedCase.assumptions.annual_events)} in annual fixed costs.</p>
            </> : commercialLoading ? <p role="status">Loading the commercial case…</p> : <p>{commercialError || 'Commercial results are unavailable.'} <button onClick={loadCommercial}>Retry comparison</button></p>}
          </div>
          <div><h3>Small Phase A trial</h3><p>{outcomes[7]}</p><p>This separate scenario tests how BrownIn responds to a local shortage and a device failure. Under its own cost assumptions, it is too small to sustain as a standalone service.</p></div>
        </div>
      </div>}
      {complete && <dl className="review-summary">
        <div><dt>Safety</dt><dd>{outcomes[0]}</dd></div>
        <div><dt>Reliability</dt><dd>{outcomes[3]} {outcomes[6]}</dd></div>
        <div><dt>Recovery</dt><dd>{outcomes[4]}</dd></div>
      </dl>}
      {complete && <p>A pilot must confirm repeatable delivery, operating costs and what the DISCOM would pay.</p>}
      {error && <p role="alert">{error}</p>}
      <div className="review-actions">
        {complete && <button className="primary" onClick={openConsole}>Open Operations <Icon name="right" /></button>}
        <button className={complete ? 'product-link' : 'primary'} disabled={busy} onClick={complete || (error && !retryStep) ? reset : run}>
          {busy ? 'Running simulation…' : complete || (error && !retryStep) ? 'Start a fresh review' : error ? 'Retry connection' : steps[index][2]}
        </button>
      </div>
      {complete && <details><summary>Economic assumptions</summary>
        <p>The base case repeats this trial {format(economics.events)} times per year and spreads ₹50,000 of installation over five years. Per delivered kWh: ₹10 utility value and ₹8 household credit. Electricity losses cost ₹8 per kWh and battery wear costs ₹1 per battery kWh. The aggregator receives ₹100 per event and pays ₹5,000 per year for operations and verification, plus installation. Credits and fees cancel in the combined net.</p>
      </details>}
      {complete && <details><summary>What would it take to break even?</summary>
        <p>{costs.break_even_events == null
          ? 'Repeating this trial cannot cover fixed costs at the assumed per-event margin.'
          : `Combined break-even requires about ${format(Math.ceil(costs.break_even_events))} events a year if each event delivers the same energy at the same rates. That frequency needs validation.`}</p>
        {minimumFee != null && maximumFee != null && <p>At {format(economics.events)} events per year, the aggregator needs at least ₹{format(minimumFee)} per event to cover its fixed costs. The utility can pay up to ₹{format(maximumFee)} per event before its estimated net turns negative, after paying household credits. {minimumFee > maximumFee && 'The fee cannot close this gap on its own. Test lower fixed costs, greater verified delivery or a higher-value service.'}</p>}
        <p>Household annual net after credits, electricity losses and wear: {economics.household_net < 0 ? '−' : ''}₹{format(Math.abs(economics.household_net))}. A viable offer also needs to cover household costs.</p>
      </details>}
      {complete && <details className="commercial-case"><summary>Commercial assumptions and downside cases</summary>
        <p>A separate 30 kW, one-hour feeder service assumes compatible inverters and existing metering. The aggregator shares software and onboarding across homes. The rates and costs below are planning assumptions for a utility study.</p>
        {!commercial && <p>Load the comparison above to see the full results.</p>}
        {commercial && <>
          <p>The base case met the full request in {commercial.cases[0].simulated_full_delivery_runs} of {commercial.cases[0].runs} seeded first events. Its lowest 15-minute relief was {format(commercial.cases[0].worst_interval_kw)} kW. Revenue uses the lowest delivered energy, capped at 30 kWh. The lower-enrollment case assumes partial delivery is paid by the kWh, with no performance penalty. Recharge and wear use the highest energy drawn across those same runs.</p>
          <p>Base assumptions: 40 events per year, ₹10,000 setup over five years and ₹3,000 annual operations and verification. The DISCOM values delivered relief at ₹12/kWh and pays ₹5/kWh in credits plus ₹170/event to the aggregator. Households pay ₹8/kWh for extra recharge losses and ₹1 per battery kWh for wear.</p>
          <div className="commercial-results">
            {commercial.cases.map((row: Result) => <article key={row.name}>
              <h3>{row.name}</h3>
              <p>{format(row.credited_kwh)} kWh credited per event · {row.assumptions.annual_events} events/year · ₹{format(row.minimum_fee * row.assumptions.annual_events)} fixed cost/year</p>
              <dl>{[['DISCOM','utility_net'],['Aggregator','aggregator_net'],['Participating households','household_net']].map(([name,key]) => <div key={key}>
                <dt>{name}</dt><dd>{row.annual_net[key]<0?'−':''}₹{format(Math.abs(row.annual_net[key]))}/year</dd>
              </div>)}</dl>
              <p><strong>{row.all_positive ? 'All three groups gain under these assumptions.' : 'At least one group loses at ₹170 per event.'}</strong></p>
              <p>{row.minimum_fee < row.maximum_fee && row.annual_net.household_net > 0
                ? `All three group totals are positive for fees strictly between ₹${format(row.minimum_fee)} and ₹${format(row.maximum_fee)} per event (rounded bounds).`
                : 'No fee makes all three group totals positive under these assumptions.'}</p>
            </article>)}
          </div>
          <p className="review-note">Household net is pooled. A pilot must check compensation per home, actual delivery and recharge, meter access, and whether the utility will pay the assumed value. The fixed costs exclude new hardware.</p>
        </>}
      </details>}
      {index > 1 && <details><summary>Review earlier results</summary>
        <ol>{outcomes.slice(0,index-1).map((item,i) => <li key={i}>{item}</li>)}</ol>
      </details>}
      {complete && <p className="review-note">Operations opens a separate workspace. These walkthrough events stay in this temporary session.</p>}
    </section>
    </main>
  </div>;
}
