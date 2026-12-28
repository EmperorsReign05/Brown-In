import evidence from './reviewer-evidence.json';
import './ServiceEvidence.css';

const {rotation: r, recovery, comparisons, thresholds, affordability: a, low} = evidence;
const n = evidence.seeds.length;
const money = (value: number) => (value < 0 ? '−' : '') + '₹' + Math.abs(value).toLocaleString('en-IN', {maximumFractionDigits: 2});
const pct = (value: number) => value.toFixed(1) + '%';
const policies = [recovery.guarded, recovery.guarded_staggered];
const names = ['Feeder-aware', 'Staggered'];
const colors = ['#126248', '#79509b'];

export function ServiceDecision() {
  return <div className="service-decision">
    <h3>Can the batteries recover in one hour?</h3>
    <p><strong>Decline the full 30 kW request.</strong> With a binding one-hour deadline, the simulator declined {evidence.hard_refusals} of {n} requests. Even four hours of uninterrupted feeder-aware charging left some energy to replace.</p>
    <p><strong>Offer {r.service_kw} kW with utility support.</strong> At 50% enrolment, rotate homes in 15- or 30-minute groups. The utility must independently cover {r.utility_kw[0]} kW of the first shortage and {r.utility_kw[1]} kW of the second.</p>
    <p>Both shortages covered in {r.covered_pairs}/{n} simulated pairs. Zero missed deadlines, zero reserve breaches and a {r.peak} kW peak. At the assumed rates the utility loses {money(-r.economics.utility)} a year.</p>
  </div>;
}

function RecoveryPlot() {
  return <>
    <h3>How much energy comes back?</h3>
    <p>After a 30 kW hour, each policy gets four uninterrupted hours to recharge the same homes. The one-hour checkpoint is an assumed benchmark. A saved household deadline belongs to its own event and starts after reconnection. Later charging cannot undo a miss.</p>
    <div className="service-chart">
      <svg viewBox="0 0 400 214" role="img" aria-label="Percentage of battery energy restored over four hours. Exact values and full recovery counts follow.">
        {[0,25,50,75,100].map(v => <g key={v}>
          <text x="38" y={181-v*1.6} textAnchor="end">{v}%</text>
          <line x1="46" x2="381" y1={176-v*1.6} y2={176-v*1.6} stroke="#c3d5cb"/>
        </g>)}
        {[0,1,2,3,4].map(h => <text key={h} x={46+82*h} y="202" textAnchor="middle">{h} h</text>)}
        {policies.map((policy,i) => <g key={i} fill={colors[i]}>
          <polyline points={'46,176 '+policy.points.map(p => (46+p.hours*82)+','+(176-p.energy_pct*1.6)).join(' ')}
            fill="none" stroke={colors[i]} strokeWidth="3" strokeDasharray={i ? '6 4' : undefined}/>
          {policy.points.map(p => <circle key={p.hours} cx={46+p.hours*82} cy={176-p.energy_pct*1.6} r="4"/>)}
        </g>)}
      </svg>
      <div>{policies.map((p,i) => <p key={i}><strong style={{color:colors[i]}}>{names[i]} {i ? '(dashed)' : '(solid)'}</strong><br/>
        {p.peak.toFixed(1)} kW mean peak · {p.overload} min above 170 kW</p>)}</div>
    </div>
    <div className="table-wrap"><table><thead><tr><th>Time</th><th>Feeder-aware</th><th>Staggered</th></tr></thead>
      <tbody>{recovery.guarded.points.map((point,i) => <tr key={i}><th>{point.hours} h</th>
        {policies.map((p,j) => <td key={j}>{pct(p.points[i].energy_pct)} energy<br/>{pct(p.points[i].restored_pct)} homes full<br/>{p.points[i].debt.toFixed(2)} kWh owed</td>)}</tr>)}</tbody></table></div>
    <p>Energy is pooled across {n} runs. Homes count as full when their event use is replaced. Debt is the mean per run. At one hour all {recovery.guarded.participants.toLocaleString('en-IN')} participation records missed full restoration under both policies.</p>
    <p>With a second 35 kW shortage after one hour, both policies cover both requests in {comparisons.guarded.covered}/{n} runs. Mean debt after the second event is {comparisons.guarded.debt.toFixed(2)} kWh with feeder-aware charging and {comparisons.guarded_staggered.debt.toFixed(2)} kWh with staggering.</p>
  </>;
}

function Enrollment() {
  return <>
    <h3>How many homes are needed?</h3>
    <p>For the guarded full-hour dispatch, the table shows the first tested enrolment that covered both shortages in all {n} runs. It assumes feeder-aware charging and no binding restoration deadline. Each request lasts an hour. Capacity scales the same batteries.</p>
    <div className="table-wrap"><table><thead><tr><th>Requests</th><th>Capacity</th><th>Recharge</th><th>Homes / 500</th></tr></thead>
      <tbody>{thresholds.map((row,i) => <tr key={i}><td>{row.first} / {row.second} kW</td><td>{Math.round(row.capacity_factor*100)}%</td><td>{row.hours} h</td><td>{row.boundary ?? 'None'}</td></tr>)}</tbody></table></div>
    <p>Tested in steps of 25 homes from 125, plus 249 in the reference case. At 249 homes, {thresholds[0].tested.at(-2)?.passed}/{n} pairs passed. Even {n}/{n} gives a {pct(evidence.interval[0]*100)}–100% Wilson interval under independent synthetic sampling. The operator must check available power for each request.</p>
  </>;
}

function Costs() {
  const e = r.economics;
  return <>
    <h3>What does a usable kW cost?</h3>
    <p><strong>30 kW with a hard one-hour deadline: {a.hard_qualifying_kw} kW qualify. Cost per kW is undefined.</strong> Without that commitment the first hour qualifies for 30 kW in five original seeds. The lowest interval delivered {a.capacity.minimum_kw.toFixed(2)} kW, capped at 30 kW for payment.</p>
    <p>The table prices that conditional first-hour service. It assumes existing compatible equipment, 40 paid events, ₹10,000 setup over five years and ₹3,000 annual operations. The DISCOM values relief at ₹12/kWh and pays ₹5/kWh to homes plus ₹170/event to the aggregator. Homes pay ₹8/kWh for extra energy and ₹1 per battery kWh for wear. The largest restoration bill came from seed {a.seed}.</p>
    <div className="table-wrap"><table><thead><tr><th>Case</th><th>Resource cost / kW-year</th><th>DISCOM spend / kW-year</th><th>DISCOM net / year</th><th>Aggregator net / year</th><th>Homes net / year</th></tr></thead>
      <tbody>{a.cases.map(c => <tr key={c.label}><th>{c.label}</th>{[c.resource,c.spend,c.utility,c.aggregator,c.household].map((v,i) => <td key={i} className={v<0?'unsafe':''}>{money(v)}</td>)}</tr>)}</tbody></table></div>
    <p>Lower wear halves the rate. Resource cost includes setup, operations, losses and wear. Credits and fees are transfers. With double wear and 20% less paid, all {a.cases[4].losing} homes in the costliest run lose money.</p>
    <h3>The rotating offer needs different terms</h3>
    <p>At {r.service_kw} kW, the same assumptions give {money(e.resource_per_kw_year)} in resource cost and {money(e.spend_per_kw_year)} in utility spending per kW-year. Annual net is {money(e.utility)} for the utility, {money(e.aggregator)} for the aggregator and {money(e.household)} across homes.</p>
    <p>The aggregator needs more than {money(e.fee_floor)} per event. The utility can afford less than {money(e.fee_ceiling)}. No fee works for both at ₹12/kWh. At ₹170/event the utility needs value above {money(e.utility_value_floor)}/kWh. This excludes the cost of the separate utility response and new equipment. All rates are illustrative.</p>
    <h3>Could several feeders share the cost?</h3>
    <p>With {r.shared.sites} comparable feeders sharing {money(r.shared.fixed)} in annual costs and paying {money(r.shared.fee)} per event, each feeder needs more than {r.shared.break_even_events} paid events a year. At 40, annual net per feeder is {money(r.shared.utility)} for the DISCOM, {money(r.shared.aggregator)} for the aggregator and {money(r.shared.household)} across homes.</p>
    <p>Each paid kWh leaves a household {money(r.shared.net_per_delivered_kwh)} after losses and wear. These gains require full payment for each home’s delivery. Extra site costs of {money(r.shared.max_extra_per_site)} per year erase the aggregator’s margin. The DISCOM needs value above {money(r.shared.min_value)}/kWh after accounting for its other response. These are conditions to verify with a utility.</p>
  </>;
}

export function ServiceEvidence({expanded=false}: {expanded?: boolean}) {
  return <div className="service-evidence">
    <ServiceDecision/>
    <details open={expanded}><summary>Recovery over four hours</summary><RecoveryPlot/></details>
    <details><summary>When to decline or replace homes</summary>
      <p>The feeder has 12.5 kWh of spare charging energy in the first hour. At 85% discharge and 90% charge efficiency, that replaces at most {r.budget_kwh.toFixed(2)} kWh delivered to appliances. The simulator checks each group’s reserve and projected recharge before dispatch.</p>
      <p>At 9 kW only {r.nine_kw_pairs}/{n} pairs passed. At 8.5 kW and 50% enrolment, losing 30% of gateways halfway through the first request triggered {r.loss_replacements} replacements across {n} runs. Both requests were covered in {r.loss_pairs_covered}/{n} pairs with {r.loss_missed} misses and {r.loss_violations} reserve breaches. At 25% enrolment only {r.low_loss_pairs}/{n} pairs passed under that fault.</p>
      <p>Without utility support the simulator declined all {r.no_utility_refusals} full requests. In a separate 25% outage test, declining both requests left {low.guarded.unserved.toFixed(2)} kWh unserved in the second hour and {low.guarded.overload} minutes of overload during recovery. Limiting backup recharge avoided overload but raised unserved energy to {low.backup_constrained.unserved.toFixed(2)} kWh. The utility still needs a fallback.</p>
    </details>
    <details><summary>Enrolment and shortage sensitivity</summary><Enrollment/></details>
    <details><summary>Cost assumptions and affordability</summary><Costs/></details>
    <p className="service-note">Separate seeded feeder simulations. These results leave your console event unchanged. The rotating policy assumes confirmed utility support and functioning chargers. No field validation.</p>
  </div>;
}
