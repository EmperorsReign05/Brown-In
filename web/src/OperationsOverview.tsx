import { CartesianGrid, ComposedChart, Legend, Line, ReferenceArea, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import './OperationsOverview.css';

export type HistoryEvent = {
  event_id: string;
  feeder_id: string;
  start: string | null;
  request_end: string | null;
  target_phase: string | null;
  transformer_id: string | null;
  requested_kw: number;
  delivered_kwh: number | null;
  participating_homes: number;
  outcome: string;
  replay_available: boolean;
};

type Point = {
  timestamp: string;
  forecast_net_load_kw: number;
  available_supply_kw: number | null;
  post_brownin_net_load_kw?: number;
  phase_estimate?: { estimated_kw: Record<string, number> };
};

const time = new Intl.DateTimeFormat('en-GB', { timeZone: 'Asia/Kolkata', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
const date = new Intl.DateTimeFormat('en-GB', { timeZone: 'Asia/Kolkata', day: 'numeric', month: 'short', year: 'numeric' });
const number = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 2 });
const clock = (millis: number) => time.format(millis);

export function requestWindow(start: string | null, end: string | null) {
  if (!start || !end) return 'Window unavailable';
  const first = Date.parse(start);
  const last = Date.parse(end);
  const day = date.format(first);
  const endDay = date.format(last);
  return `${day}, ${clock(first)}–${day === endDay ? '' : `${endDay}, `}${clock(last)} IST`;
}

export function OperationsChart({ forecast, recorded, start, end, request, phase, refused }:
  { forecast: Point[]; recorded: Point[]; start: string | null; end: string | null; request: number; phase?: string; refused: boolean }) {
  const first = start ? Date.parse(start) : null;
  const last = end ? Date.parse(end) : null;
  // The contextual forecast has its own time axis; recorded readings stay on the event clock.
  const points = phase ? recorded.map(point => ({
    time: Date.parse(point.timestamp), requested: request, estimated: point.phase_estimate?.estimated_kw[phase],
  })) : recorded.length ? recorded.map(point => ({
    time: Date.parse(point.timestamp), baseline: point.forecast_net_load_kw,
    supply: point.available_supply_kw, recordedLoad: point.post_brownin_net_load_kw,
  })) : forecast.map(point => ({
    time: Date.parse(point.timestamp), forecast: point.forecast_net_load_kw,
    supply: point.available_supply_kw,
  }));
  const showWindow = first !== null && last !== null && points.length > 0 &&
    first <= points.at(-1)!.time && last > points[0].time;
  const ticks = points.filter((_, index) => index % 2 === 0).map(point => point.time);
  return <section className="panel operations-chart" id="forecast" tabIndex={-1} aria-labelledby="operations-chart-title">
    <h2 id="operations-chart-title">{phase ? `Phase ${phase} relief` : 'Load vs available supply'}</h2>
    <p>{phase ? 'Requested reduction and recorded estimates on the target phase.' :
      recorded.length ? 'Recorded simulation snapshots, including staged reconnection when available.' :
      'Seeded feeder forecast. The shaded band marks the simulation request window when it overlaps the forecast.'}</p>
    {points.length ? <div className="chart" role="group" aria-label={phase ? 'Target phase power over time' : 'Feeder power over time'}>
      <ResponsiveContainer width="100%" height={245}>
        <ComposedChart data={points} margin={{ top: 4, right: 10, left: 0 }}>
          <CartesianGrid vertical={false} stroke="#dce8e1" />
          <XAxis dataKey="time" type="number" domain={showWindow ? [
            Math.min(first!, points[0].time), Math.max(last!, points.at(-1)!.time),
          ] : ['dataMin', 'dataMax']} ticks={Array.from(new Set(ticks))} tickFormatter={clock} minTickGap={28} />
          <YAxis width={52} unit=" kW" />
          <Tooltip labelFormatter={value => `${date.format(Number(value))}, ${clock(Number(value))} IST`}
            formatter={(value: number) => `${number.format(value)} kW`} />
          <Legend />
          {showWindow && <ReferenceArea x1={first!} x2={last!} fill="#efbd59" fillOpacity={0.25} />}
          {phase ? <>
            <Line isAnimationActive={false} dataKey="requested" name="Requested relief" stroke="#94630d" strokeDasharray="5 4" dot={false} />
            <Line isAnimationActive={false} dataKey="estimated" name="Recorded phase estimate" stroke="#126248" strokeWidth={2} dot={{ r: 2 }} />
          </> : <>
            <Line isAnimationActive={false} dataKey={recorded.length ? 'baseline' : 'forecast'} name={recorded.length ? 'Model baseline' : 'Forecast net load'} stroke="#226d98" strokeWidth={2} dot={false} />
            <Line isAnimationActive={false} dataKey="supply" name="Available supply" stroke="#94630d" strokeDasharray="6 4" dot={false} />
            {!!recorded.length && <Line isAnimationActive={false} dataKey="recordedLoad" name="Recorded simulated load" stroke="#126248" strokeWidth={2} dot={{ r: 2 }} />}
          </>}
        </ComposedChart>
      </ResponsiveContainer>
    </div> : <p className="operations-chart-empty">{refused ? 'Approval was blocked, so there are no recorded phase readings.' :
      'Phase readings appear after an approved event starts.'}</p>}
  </section>;
}

export function EventHistory({ events, open }: { events: HistoryEvent[] | undefined; open: (event: HistoryEvent, destination: 'proof' | 'safety-case') => void }) {
  return <section className="panel operations-history" id="recent-events" tabIndex={-1} aria-labelledby="recent-events-title">
    <h2 id="recent-events-title">Recent events</h2>
    {events === undefined ? <p>Event history is unavailable.</p> : !events.length ?
      <p>No events on this feeder yet. Create a proposal to start the history.</p> :
      <ul className="operations-event-list">
        {events.map(event => <li key={event.event_id}>
          <div><strong>{event.event_id} · {event.feeder_id}{event.target_phase && ` / ${event.transformer_id ?? 'Transformer'} · Phase ${event.target_phase}`}</strong>
            <small>{requestWindow(event.start, event.request_end)}</small></div>
          <div><span>{number.format(event.requested_kw)} kW requested</span>
            <small>{event.delivered_kwh == null ? 'No interval delivery recorded' : `${number.format(event.delivered_kwh)} kWh on target`} · {event.participating_homes} homes reported open</small></div>
          <div className="operations-event-links"><span className="operations-outcome" data-outcome={event.outcome}>{event.outcome}</span>
            <button className="product-link" aria-label={`Audit ${event.event_id}`} onClick={() => open(event, 'safety-case')}>Audit</button>
            {event.replay_available && <button className="product-link" aria-label={`Replay ${event.event_id}`} onClick={() => open(event, 'proof')}>Replay</button>}
          </div>
        </li>)}
      </ul>}
  </section>;
}
