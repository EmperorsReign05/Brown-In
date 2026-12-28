import { wakeApi } from './wakeApi';
import { useDemoHeartbeat } from './useDemoHeartbeat';
import { Icon } from './Icon';
import { ServiceEvidence } from './ServiceEvidence';
import { RotatingDispatch } from './RotatingDispatch';
import { useEffect, useRef, useState } from 'react';
import './ReviewerTour.css';

const faults = {
  gateway_loss: ['Gateway loss', 'The emulated local relay returns to grid supply when communication drops.'],
  stale_telemetry: ['Stale telemetry', 'An old reading makes the home unsafe to count toward relief.'],
  invalid_capacity: ['Invalid battery capacity', 'The next controller check releases the home before using the invalid capacity.'],
  consent_loss: ['Consent withdrawal', 'The next controller check releases the home after consent is withdrawn.'],
} as const;

type Fault = keyof typeof faults;
type EventState = {
  status: string;
  deficit_kw: number;
  relief_kw: number;
  active_homes: number;
  recovery_unavailable: boolean;
  rebound: {grid_required_kwh: number} | null;
  delivery: {latest_shortfall_kw: number | null} | null;
  step_index: number;
};
type Release = {home_id: string; reason: string; relay_state: string};
type Props = {apiBase: string; finish: () => void};

const number = (value: number) => value.toFixed(2);
const actions = ['Start a simulated event', 'Inject fault and advance 15 minutes', 'Reconnect and read event state', 'Abort simulated event', 'Verify replay'];

export function FailureWalkthrough({apiBase, finish}: Props) {
  const [fault, setFault] = useState<Fault>('gateway_loss');
  const [stage, setStage] = useState(0);
  const [before, setBefore] = useState<EventState>();
  const [after, setAfter] = useState<EventState>();
  const [stopped, setStopped] = useState<EventState>();
  const [release, setRelease] = useState<Release>();
  const [matched, setMatched] = useState<boolean>();
  const [reconciled, setReconciled] = useState<boolean>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const session = useRef('');
  useDemoHeartbeat(apiBase, session);
  const event = useRef('');
  const title = useRef<HTMLHeadingElement>(null);
  useEffect(() => { window.scrollTo(0, 0); title.current?.focus(); }, []);

  async function request(path: string, body?: object) {
    if (path === '/demo/session') await wakeApi(apiBase);
    const response = await fetch(apiBase + path, {
      method: body ? 'POST' : 'GET',
      cache: 'no-store',
      headers: {'Content-Type': 'application/json', ...(session.current ? {'X-BrownIn-Session': session.current} : {})},
      body: body ? JSON.stringify(body) : undefined,
      signal: AbortSignal.timeout(60000),
    });
    if (response.status === 410) throw new Error('This demo session expired. Start a fresh failure trial.');
    if (response.status === 503) throw new Error('The demo is temporarily unavailable. Start a fresh failure trial and try again.');
    if (!response.ok) throw new Error(`The API returned HTTP ${response.status}. Start a fresh failure trial to retry safely.`);
    return response.json();
  }

  async function advance() {
    setBusy(true);
    try {
      if (stage === 0) {
        const {session: token} = await request('/demo/session', {});
        if (!token) throw new Error('Could not open an isolated simulation.');
        session.current = token;
        const {event_id} = await request('/events', {feeder_id: 'F-12', forecast_deficit_kw: 30});
        event.current = '/events/' + event_id;
        await request(event.current + '/proposal');
        await request(event.current + '/approve', {});
        setBefore(await request(event.current + '/step', {}));
      } else if (stage === 1) {
        const evidence = await request(event.current + '/safety-case');
        const active = evidence.replay.dispatches.find((d: {status: string}) => d.status === 'relay_confirmed_open');
        if (!active) throw new Error('No active simulated relay is available for the fault.');
        const injected = await request(event.current + '/inject-fault', {type: fault, count: 1, home_id: active.home_id});
        setAfter(await request(event.current + '/step', {}));
        const audit = (await request(event.current + '/safety-case')).audit;
        const released = audit.filter((row: {type: string}) => row.type === 'release')
          .map((row: {payload: string}) => JSON.parse(row.payload) as Release)
          .find((row: Release) => injected.home_ids.includes(row.home_id));
        setRelease(released);
      } else if (stage === 2) {
        const current: EventState = await request(event.current + '/state');
        const same = current.status === after?.status && current.active_homes === after.active_homes
          && current.relief_kw === after.relief_kw && current.step_index === after.step_index;
        setReconciled(same);
      } else if (stage === 3) {
        setStopped(await request(event.current + '/abort', {}));
      } else {
        const result = await request(event.current + '/verify-replay', {});
        setMatched(result.matched);
      }
      setStage(stage + 1);
    } catch (failure) {
      setError(failure instanceof TypeError || (failure instanceof DOMException && failure.name === 'TimeoutError')
        ? 'The simulation server is taking longer than expected. Try again shortly.'
        : failure instanceof Error ? failure.message : 'Simulation unavailable.');
    } finally {
      setBusy(false);
    }
  }

  function reset() {
    session.current = '';
    event.current = '';
    setError('');
    setBefore(undefined);
    setAfter(undefined);
    setStopped(undefined);
    setRelease(undefined);
    setMatched(undefined);
    setReconciled(undefined);
    setStage(0);
  }

  return <main className="review-page">
    <header><button onClick={finish}><Icon name="left" /> Project overview</button></header>
    <section>
      <small>F-12 · ISOLATED SIMULATION</small>
      <h1 ref={title} tabIndex={-1}>Failure walkthrough</h1>
      <p>Choose one fault and follow the event through release, operator stop and replay.</p>
      <label>Simulated fault<select value={fault} onChange={e => setFault(e.target.value as Fault)} disabled={busy || stage > 0}>
        {Object.entries(faults).map(([key, [label]]) => <option key={key} value={key}>{label}</option>)}
      </select></label>
      <p>{faults[fault][1]}</p>
      <div aria-live="polite">
        {before && <p>Before the fault: {number(before.relief_kw)} kW of simulated relief from {before.active_homes} homes, against a {before.deficit_kw} kW request.</p>}
        {after && <div className="review-result">
          <h2>After the fault</h2>
          <p>{release ? <><strong>{release.home_id}</strong> released. Emulated relay: {release.relay_state}. Reason: {release.reason.replaceAll('_', ' ').toLowerCase()}.</> : 'The audit did not confirm release of the selected home.'}</p>
          <p>Latest interval shortfall: <strong>{after.delivery?.latest_shortfall_kw == null ? 'Unavailable' : number(after.delivery.latest_shortfall_kw) + ' kW'}</strong>. Current simulated relief: {number(after.relief_kw)} kW.</p>
        </div>}
        {stage === 2 && <p>Read back the stored event after reconnecting to the API. This checks what a returning operator sees.</p>}
        {reconciled !== undefined && <p><strong>{reconciled ? 'Stored state matches after reconnect.' : 'Stored state differs after reconnect.'}</strong> A real controller restart requires independent device and meter reconciliation.</p>}
        {stage === 3 && <p>Use emergency abort when relief falls short and continued operation cannot be justified, or when device state is uncertain. Arrange a utility response for any remaining shortage.</p>}
        {stopped && <p><strong>Event {stopped.status}.</strong> {stopped.active_homes} simulated relays remain open. {stopped.recovery_unavailable || !stopped.rebound ? 'Recharge projection unavailable. Resolve equipment data before planning recharge.' : `Projected grid recharge: ${number(stopped.rebound.grid_required_kwh)} kWh. Check feeder headroom before charging.`}</p>}
        {matched !== undefined && <p><strong>{matched ? 'Replay matched, including the recovery result.' : 'Replay differed. Inspect the recorded event before relying on it.'}</strong></p>}
      </div>
      {error && <p role="alert">{error}</p>}
      <button className="primary" disabled={busy} onClick={stage === actions.length || error ? reset : advance}>
        {busy ? 'Running simulation…' : stage === actions.length || error ? 'Start a fresh failure trial' : actions[stage]}
      </button>
      {matched !== undefined && <details><summary>Could another group cover a lost gateway?</summary>
        <p>Choose Compare utility support. At 50% enrolment, replacement homes can cover the lost gateways. Try 25% and rerun the comparison. Choose Test more utility support to see whether a smaller second offer works.</p>
        <RotatingDispatch request={request} faultExample />
        <ServiceEvidence />
      </details>}
      <p className="review-note">This exercise uses emulated devices. A server restart can erase temporary sessions. Physical switching, restart recovery and grid protection need field and lab validation.</p>
    </section>
  </main>;
}
