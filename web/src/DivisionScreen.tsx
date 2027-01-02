import { useEffect, useRef, useState, type FormEvent } from 'react';
import { ProductHeader } from './ProductHeader';
import { Icon } from './Icon';
import './DivisionScreen.css';
import { savedDivision, savedPortfolio } from './savedEvidence';

type Line = { name: string; quantity: number; rate: number; amount: number; treatment: string };
type Case = {
  illustrative_compatible_sites: number;
  assumed_annual_gross_utility_value: number | null;
  pilot: { gross_cost: number; net_cost: number; net_cash_cost: number; buyer_lines: Line[];
    funding: { grant: number; eligible_cost: number } };
  buyer: { annual_cost: number; first_12_month_cost: number; term_undiscounted_cost: number;
    term_cost_npv: number; minimum_verified_gross_value_for_renewal: number;
    minimum_verified_gross_value_for_term: number; annual_renewal_fee_ceiling: number | null; annual_full_term_fee_ceiling: number | null;
    term_net_value_npv: number | null; term_pricing_passes: boolean; post_pilot_lines: Line[] };
  vendor: { one_time_implementation: number; pilot_invoice: number; annual_recurring_invoice_floor: number;
    annual_pretax_contribution_at_floor: number; annual_cost: number; equivalent_upfront_invoice_npv_at_buyer_rate: number;
    annual_cost_lines: Line[]; pilot_cost_lines: Line[] };
  households: { total_payment: number; groups: { homes: number; bill_change_per_home: number;
    wear_per_home: number; payment_per_home: number; net_per_home: number }[] };
  resources: { pilot_nonenergy_cost: number; annual_nonenergy_cost: number };
  cash: { buyer_peak_cash_deficit: number; vendor_peak_cash_deficit: number };
};
type Funding = 'no_grant' | 'partial' | 'max_rate';
export type Business = { decision: string; reason: string; scenarios: Record<Funding, Case>;
  sources: Record<'addendum' | 'call' | 'tata', string> };
type Policy = 'ordinary' | 'staggered' | 'charge_only' | 'guarded';
type Run = { decision: string; initial_request_kw: number; initial_relief_kw: number; initial_residual_kw: number;
  safe_charge_moves: number; shifted_homes: number; fallback_kwh: number; missed_deadlines: number; recovery_debt_kwh: Record<string, number>;
  settlement: { added_bill_rs: number; added_wear_rs: number; household_make_whole_rs: number;
    homes_with_added_cost: number; worst_home_net_after_rs: number } };
type Metrics = { peak_kw: number; mean_overload_kwh: number; mean_household_unserved_kwh: number;
  total_missed_deadlines: number; device_limited_misses: number; additional_misses: number;
  deadline_debt_kwh: number; matched_fallback_kwh: number; avoided_overload_kwh: number;
  initial_fallback_kwh: number; background_fallback_kwh: number; uncontrolled_fallback_kwh: number;
  avoided_overload_kwh_replay_ci: number[] };
export type Replay = {
  settings: { total_homes: number; held_out_windows: number; feeder_limit_kw: number; transformer_limits_kw: number[] };
  policies: Record<Policy, Metrics>;
  recovery_upgrade: { affected_devices: number; policies: Pick<Record<Policy, Metrics>, 'staggered' | 'charge_only'> };
  congestion_benchmark: { pulse_minutes: number; added_kw_per_phase: number;
    pulse: { windows: unknown[]; improved_windows: number; material_windows: number; windows_with_room: number;
      reduction_pct: number; charge_only: Metrics; avoided_with_room_kwh: number; baseline_with_room_kwh: number };
    sustained: { charge_only: Metrics } };
  forecast_error_sensitivity: { additional_kw_per_phase: number; avoided_overload_kwh: number; adverse_corner_avoided_kwh: number; adverse_corner_windows_worse: number }[];
  cases: { id: number; profile: string; phase: number; operator_abort_slot: number; offline_homes: number;
    policies: Record<Policy, Run> }[];
  sources: Record<'load' | 'candidate' | 'equipment' | 'tariff', { url: string; scope: string }>;
  source_fingerprint: string;
};

const policies = {
  staggered: 'Tuned staggering', charge_only: 'BrownIn charge-only',
} as const;
const fundingNames: Record<Funding, string> = {
  no_grant: 'No grant', partial: 'Partial aid · illustrative', max_rate: 'Maximum aid · illustrative',
};
const lineLabels: Record<string, string> = {
  vendor_invoice: 'Vendor invoice', eligible_cash: 'Potentially eligible', eligible_in_kind: 'In-kind',
  eligible_overhead: 'Capped overhead', excluded_cash: 'Excluded in model', external_resource: 'Buyer expense',
  transfer: 'Household payment', vendor_cost: 'Vendor expense',
};
const costFields = {
  site_setup: 'Onboarding per site', central_integration: 'Shared integration and security',
  metering: 'New metering per site', site_support: 'Annual support per site', shared_support: 'Annual shared hosting',
  business_overhead: 'Annual vendor overhead', annual_verification: 'Annual independent verification',
  annual_fallback: 'Annual utility fallback', other_pilot_cost: 'Additional pilot costs',
  other_annual_cost: 'Additional annual costs',
};
const money = (n: number | null) => n === null ? 'Unverified' : n.toLocaleString('en-IN', {
  style: 'currency', currency: 'INR', maximumFractionDigits: 0,
});
const number = (n: number) => n.toLocaleString('en-IN', { maximumFractionDigits: 2 });
const rupees = (n: number) => `₹${number(n)}`;

async function read<T>(base: string, path: string, body?: Record<string, number | string>, timeout = 65000): Promise<T> {
  const response = await fetch(`${base}/evidence/${path}`, {
    cache: 'no-store', signal: AbortSignal.timeout(timeout),
    ...(body && {method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body)}),
  });
  if (!response.ok) throw new Error('The evidence could not be loaded. Check the inputs or retry the connection.');
  return response.json();
}

const storageKey = 'brownin.division.v1';
type Draft = Record<string, string>;
type SavedPricing = { dirty: boolean; draft: Draft; business?: Business; funding: Funding; packaging: string; source: string };

function restorePricing(): SavedPricing | null {
  try {
    const item: SavedPricing = JSON.parse(sessionStorage.getItem(storageKey) ?? 'null');
    return item?.source === savedPortfolio.source_fingerprint ? item : null;
  } catch { return null; }
}

function limitLabel(value: number | null) {
  if (value === null) return 'Enter annual value';
  return value < 0 ? 'No affordable licence' : money(value);
}

function CostTable({ lines }: {lines: Line[]}) {
  return <div className="division-table" tabIndex={0} role="region" aria-label="Cost calculation table">
    <table><thead><tr><th scope="col">Cost</th><th scope="col">Quantity</th><th scope="col">Rate</th>
      <th scope="col">Amount</th><th scope="col">Treatment</th></tr></thead>
      <tbody>{lines.map(line => <tr key={line.name}><th scope="row">{line.name}</th><td>{number(line.quantity)}</td>
        <td>{money(line.rate)}</td><td>{money(line.amount)}</td><td>{lineLabels[line.treatment]}</td></tr>)}</tbody></table>
  </div>;
}

export function DivisionScreen({ apiBase, home, openAudit, openConsole, embedded = false }: {
  apiBase: string; home: () => void; openAudit: () => void; openConsole?: () => void; embedded?: boolean;
}) {
  const title = useRef<HTMLHeadingElement>(null);
  useEffect(() => { title.current?.focus({ preventScroll: true }); }, []);
  const [saved] = useState(restorePricing);
  const [business, setBusiness] = useState<Business>(saved?.business ?? savedDivision.business);
  const [replay, setReplay] = useState<Replay>(savedPortfolio);
  const [funding, setFunding] = useState<Funding>(saved?.funding ?? 'no_grant');
  const [packaging, setPackaging] = useState(saved?.packaging ?? 'managed');
  const [draft, setDraft] = useState<Draft>(saved?.draft ?? {});
  const [dirty, setDirty] = useState(saved?.dirty ?? false);
  const [caseId, setCaseId] = useState('');
  const [attempt, setAttempt] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [connection, setConnection] = useState<'connecting' | 'ready' | 'offline' | 'mismatch'>('connecting');
  const [livePricing, setLivePricing] = useState(!!saved?.business);
  const [resetVersion, setResetVersion] = useState(0);

  useEffect(() => {
    let active = true;
    read<Replay>(apiBase, 'portfolio', undefined, 9000).then(evidence => {
      if (!active) return;
      if (evidence.source_fingerprint !== savedPortfolio.source_fingerprint) {
        setConnection('mismatch');
        return;
      }
      setReplay(evidence);
      setConnection('ready');
    }).catch(() => { if (active) setConnection('offline'); });
    return () => { active = false; };
  }, [apiBase, attempt]);

  useEffect(() => {
    try {
      sessionStorage.setItem(storageKey, JSON.stringify({
        draft, dirty, funding, packaging, source: savedPortfolio.source_fingerprint,
        business: livePricing ? business : undefined,
      }));
    } catch { /* The screen also works when session storage is unavailable. */ }
  }, [business, draft, dirty, funding, livePricing, packaging]);

  function reset() {
    setDraft({}); setDirty(false); setError(''); setFunding('no_grant'); setPackaging('managed'); setCaseId('');
    setBusiness(savedDivision.business); setLivePricing(false); setResetVersion(value => value + 1);
  }

  function captureDraft(form: HTMLFormElement) {
    setDraft(Object.fromEntries([...new FormData(form)].map(([key, value]) => [key, String(value)])));
    setDirty(true);
  }

  async function calculate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (connection !== 'ready' || busy) return;
    setBusy(true); setError('');
    const data = new FormData(event.currentTarget);
    const body: Record<string, number | string> = { preset: String(data.get('preset')) };
    for (const [key, value] of data) {
      if (key !== 'preset' && typeof value === 'string' && value.trim() !== '') body[key] = Number(value);
    }
    try {
      const result = await read<Business & { source_fingerprint: string }>(apiBase, 'division-business', body);
      if (result.source_fingerprint !== savedPortfolio.source_fingerprint) {
        setConnection('mismatch');
        throw new Error('Releases differ. The previous calculation is still displayed.');
      }
      setBusiness(result); setLivePricing(true); setDirty(false);
    } catch (err) { setError((err as Error).message); }
    finally { setBusy(false); }
  }

  const selected = business.scenarios[funding];
  const event = replay.cases.find(row => String(row.id) === caseId)
    ?? replay.cases.find(row => row.policies.charge_only.safe_charge_moves > 0) ?? replay.cases[0];
  const model = replay.policies.charge_only;
  const upgrade = replay.recovery_upgrade;
  const stress = replay.congestion_benchmark;
  const ceiling = selected.buyer.annual_full_term_fee_ceiling;
  const netValue = selected.buyer.term_net_value_npv;
  const annualValue = selected?.assumed_annual_gross_utility_value ?? null;
  return <div className={embedded ? 'division-page division-embedded' : 'division-page'}>
    {!embedded && <ProductHeader home={home}>
      <button className="product-link" onClick={openConsole}>Operations console <Icon name="right" /></button>
    </ProductHeader>}
    <main className="division-main">
      <header className="division-hero">
        <span className="surface-label">DISCOM procurement · simulation evidence</span>
        <h1 ref={title} tabIndex={-1}>Division business case</h1>
        <p>BrownIn helps a utility coordinate recharge across compatible backup batteries. An integrator installs the software and the utility renews support if measured savings justify the full cost.</p>
        <nav aria-label="Business case sections">
          <a href="#division-decision">Decision and pricing</a><a href="#division-replay">Matched replay</a>
          <a href="#division-approval">Pilot requirements</a>
        </nav>
      </header>
      {connection !== 'ready' && <div className="division-note" role="status">
        <p>{connection === 'connecting' ? 'API warming up.' : connection === 'mismatch' ? 'The API and site are on different releases.' : 'API unavailable.'}
          {' '}{livePricing ? 'Showing your last applied scenario from this release.' : 'Viewing saved, read-only simulation evidence.'}</p>
        {connection !== 'connecting' && <button className="product-link" onClick={() => { setConnection('connecting'); setAttempt(value => value + 1); }}>Retry evidence</button>}
      </div>}
        <section id="division-decision" className="panel division-block">
          <h2>Pilot-stage business case</h2>
          <p>Test what a utility could afford to pay for BrownIn after covering implementation, operating costs and household compensation.</p>
          <details><summary>Who pays and what they receive</summary>
            <p>The DISCOM or its integration partner pays for setup and software. Forecasting and charger coordination must earn renewal by improving on a tuned timer after allowing for equipment upgrades, metering and the utility’s independent fallback.</p>
            <p>Household receipts in the console use a separate demo rule of ₹8 per credited kWh. The receipt includes credited intervals during staged reconnection; Audit shows their sum. A real pilot would agree compensation and verify delivery separately.</p>
          </details>
          <form key={resetVersion} onSubmit={calculate} onChange={event => captureDraft(event.currentTarget)} className="division-form">
            <fieldset disabled={busy}>
            <div className="division-pricing-controls">
              <label>Illustrative annual utility value (₹)<input name="assumed_annual_gross" type="number" min="0" max="1000000000" step="any"
                defaultValue={draft.assumed_annual_gross ?? business.scenarios.no_grant.assumed_annual_gross_utility_value ?? ''} required aria-describedby="annual-value-scope" /></label>
              <label>Pilot funding<select value={funding} onChange={e => { e.stopPropagation(); setFunding(e.target.value as Funding); }}>
                {Object.entries(fundingNames).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
              </select></label>
              <button className="primary" type="submit" disabled={busy || connection !== 'ready'}>{busy ? 'Calculating…' : 'Recalculate pricing'}</button>
            </div>
            <p id="annual-value-scope">Use annual cost avoided versus the best comparable alternative, net of energy and billing changes. Leave licence, fallback and other costs in the cost inputs so each is counted once. The starting value is an example.</p>
            <details className="division-cost-inputs">
              <summary>Edit quantities and rates <span>Illustrative costs · no quote</span></summary>
              <div className="division-fields">
                <label>Cost sensitivity<select name="preset" defaultValue={draft.preset ?? 'reference'}>
                  <option value="reference">Reference</option><option value="higher_cost">Higher support and fallback</option>
                  <option value="existing_controls">Existing compatible controls</option>
                </select></label>
                <label>Potential sites<input name="sites" type="number" min="1" max="50000" defaultValue={draft.sites ?? '100'} required /></label>
                <label>Partial aid amount (₹)<input name="modelled_award_limit" type="number" min="0" max="50000000" defaultValue={draft.modelled_award_limit ?? '1000000'} /></label>
                <label>Grant balance received<select name="grant_month" defaultValue={draft.grant_month ?? '6'}><option value="6">Month 6</option><option value="9">Month 9</option></select></label>
                <label>Acceptance invoice paid<select name="acceptance_month" defaultValue={draft.acceptance_month ?? '6'}><option value="6">Month 6</option><option value="9">Month 9</option></select></label>
              </div>
              <div className="division-fields">
                {Object.entries(costFields).map(([key, label]) => <label key={key}>{label} (₹)<input name={key} type="number" min="0" max="100000000" defaultValue={draft[key] ?? ''} placeholder="Use preset rate" /></label>)}
              </div>
              <p>Enter all incremental buyer costs before comparing procurement options. Use the last two cost fields for items outside the quoted BrownIn scope. View applied rates in the ledgers below.</p>
            </details>
            {(error || busy || dirty) && <p role={error ? 'alert' : 'status'}>{error
              ? error + ' Showing the last applied scenario.'
              : busy ? 'Applying planning inputs…' : 'Draft edits. Results use the last applied inputs.'}</p>}
            <button type="button" className="product-link" disabled={busy} onClick={reset}>Reset scenario</button>
            </fieldset>
          </form>
          <div className="division-metrics" aria-live="polite">
            <div><span>Annual utility value</span><strong>{money(annualValue)}</strong><small>Applied example · {selected.illustrative_compatible_sites.toLocaleString('en-IN')} sites</small></div>
            <div><span>Required annual utility value</span><strong>{money(selected.buyer.minimum_verified_gross_value_for_term)}</strong><small>Includes the pilot and five years of service</small></div>
            <div><span>Minimum annual licence</span><strong>{money(selected.vendor.annual_recurring_invoice_floor)}</strong><small>Modeled cost and vendor margin</small></div>
            <div><span>Maximum affordable annual licence</span><strong>{limitLabel(ceiling)}</strong><small>After other costs and the utility savings target</small></div>
          </div>
          <div className="division-note" role="status">
            {selected.buyer.term_pricing_passes
              ? <p><strong>Illustrative case clears threshold.</strong> The modeled annual licence range is {money(selected.vendor.annual_recurring_invoice_floor)} to {money(ceiling)}.</p>
              : annualValue === null ? <p>Enter an annual utility value to price the scenario.</p>
              : <p><strong>Illustrative case falls short.</strong> Additional annual value required {money(Math.max(0, selected.buyer.minimum_verified_gross_value_for_term - annualValue))}.</p>}
            {netValue !== null && <p>{netValue < 0 ? 'Funding gap (NPV)' : netValue > 0 ? 'Projected surplus (NPV)' : 'Break-even (NPV)'}
              {' '}<strong>{money(Math.abs(netValue))}</strong> over the full term at the licence floor.</p>}
          </div>
          <p>At the same costs, the annual value hurdle is <strong>{money(business.scenarios.no_grant.buyer.minimum_verified_gross_value_for_term)} without aid</strong> and <strong>{money(business.scenarios.max_rate.buyer.minimum_verified_gross_value_for_term)} with maximum illustrative aid</strong>.</p>
          <details><summary>Renewal-only pricing</summary>
            <p>Once pilot costs are paid, the annual value hurdle is {money(selected.buyer.minimum_verified_gross_value_for_renewal)}
              {' '}and the affordable annual licence ceiling is {limitLabel(selected.buyer.annual_renewal_fee_ceiling)} at the applied value. Pilot aid does not change renewal-only pricing.</p>
          </details>
          <details><summary>Signed calculation and download</summary>
            <p>Full-term buyer NPV at the licence floor {money(netValue)}. Signed affordable annual licence {money(ceiling)}.</p>
            <button onClick={() => {
              const url = URL.createObjectURL(new Blob([JSON.stringify({ source_fingerprint: replay.source_fingerprint, funding, business }, null, 2)], {type: 'application/json'}));
              const link = document.createElement('a');
              link.href = url; link.download = 'brownin-division-pricing.json'; link.click();
              window.setTimeout(() => URL.revokeObjectURL(url), 1000);
            }}>Download applied pricing and ledgers</button>
          </details>
          <p className="division-status"><strong>{business.decision}.</strong> {business.reason} No aid has been awarded.</p>
        </section>
        <section className="panel division-block" aria-labelledby="division-costs">
          <div className="division-decision"><div><h2 id="division-costs">What each party pays</h2>
            <p>Six-month pilot plus five renewal years, using an 8.3% discount rate and a 10% utility savings hurdle.</p></div>
            <label>Software offer<select value={packaging} onChange={e => setPackaging(e.target.value)}>
              <option value="managed">Implementation + managed licence</option><option value="bundled">Perpetual licence + priced support</option>
            </select></label>
          </div>
          <div className="division-metrics">
            <div><span>{packaging === 'managed' ? 'One-time implementation invoice' : 'Equivalent vendor invoice in present rupees'}</span>
              <strong>{money(packaging === 'managed' ? selected.vendor.one_time_implementation : selected.vendor.equivalent_upfront_invoice_npv_at_buyer_rate)}</strong>
              <small>{packaging === 'managed' ? 'Pilot licence billed separately' : 'Same support term, no added subscription'}</small></div>
            <div><span>Utility cost in first 12 months</span><strong>{money(selected.buyer.first_12_month_cost)}</strong><small>Modeled net of selected aid</small></div>
            <div><span>Full-term utility cost today</span><strong>{money(selected.buyer.term_cost_npv)}</strong><small>{money(selected.buyer.term_undiscounted_cost)} before discounting</small></div>
            <div><span>Household compensation per year</span><strong>{money(selected.households.total_payment)}</strong><small>Illustrative make-whole and premium</small></div>
          </div>
          {packaging === 'bundled' && <p className="division-note">This is the present-value equivalent of the managed-service invoices. Cash and funding estimates below still use the managed-service schedule. A bundled bid needs separate warranty, payment and grant terms. <a href={business.sources.tata}>Tata Power’s amended tender</a></p>}
          <details><summary>Utility funding, cash timing and full costs</summary>
            <p>Pilot costs {money(selected.pilot.gross_cost)}. Modeled eligible scope {money(selected.pilot.funding.eligible_cost)}. Aid to the utility {money(selected.pilot.funding.grant)}. Utility share {money(selected.pilot.net_cost)}, including in-kind staff. Peak cash requirement {money(selected.cash.buyer_peak_cash_deficit)}. Annual renewal cost including fallback {money(selected.buyer.annual_cost)}.</p>
            <CostTable lines={[...selected.pilot.buyer_lines, ...selected.buyer.post_pilot_lines]} />
          </details>
          <details><summary>Vendor invoices, cost and working capital</summary>
            <p>Pilot invoice {money(selected.vendor.pilot_invoice)}. Annual operating cost {money(selected.vendor.annual_cost)}. Annual pre-tax contribution {money(selected.vendor.annual_pretax_contribution_at_floor)} after allocated costs. Peak working capital {money(selected.cash.vendor_peak_cash_deficit)} under the modelled payment dates. No performance payment included.</p>
            <CostTable lines={[...selected.vendor.pilot_cost_lines, ...selected.vendor.annual_cost_lines]} />
          </details>
          <details><summary>Household reimbursement and resource costs</summary>
            <p>{selected.households.groups.reduce((total, group) => total + group.homes, 0).toLocaleString('en-IN')} assumed participating households.</p>
            <ul>{selected.households.groups.map((g, i) => <li key={i}>{g.homes} assumed participants · {money(g.bill_change_per_home)} added bill, {money(g.wear_per_home)} wear, {money(g.payment_per_home)} payment and {money(g.net_per_home)} net per home/year.</li>)}</ul>
            <p>Independent opt-outs carry no payment or charge. Resource cost excluding energy is {money(selected.resources.pilot_nonenergy_cost)} for the pilot and {money(selected.resources.annual_nonenergy_cost)} per renewal year. Internal fees and public grants are transfers. Include dispatch and rebound energy when testing actual value.</p>
          </details>
        </section>
        <section id="division-replay" className="panel division-block">
          <span className="surface-label">Synthetic network · published load anchors</span>
          <h2>How much help does the grid still need?</h2>
          <p>BrownIn moves charging to quieter periods while preserving backup for a second outage. Utility relief includes the initial shortage and overload during recharge. Across {replay.settings.held_out_windows} simulations of {replay.settings.total_homes} homes, both policies use the same 75-, 105- and 135-minute deadlines.</p>
          <div className="division-table recovery-table"><table>
            <thead><tr><th scope="col">Charging policy</th><th scope="col">Utility relief needed</th>
              <th scope="col">Missed deadlines</th></tr></thead>
            {[replay.policies, upgrade.policies].map((rows, index) => (
              <tbody key={index}>
                <tr><th colSpan={3} scope="rowgroup">{index ? `Faster chargers at ${upgrade.affected_devices} homes · modeled` : 'Existing chargers'}</th></tr>
                {(['staggered', 'charge_only'] as const).map(key => (
                  <tr key={key}><th scope="row">{policies[key]}</th>
                    <td>{number(rows[key].matched_fallback_kwh)} kWh</td><td>{rows[key].total_missed_deadlines}</td></tr>
                ))}
              </tbody>
            ))}
          </table></div>
          <p className="division-note"><strong>{number(upgrade.policies.charge_only.avoided_overload_kwh)} kWh less utility relief with the same upgrades.</strong>
            {' '}Both policies met every deadline. The highest feeder load stayed at {number(upgrade.policies.charge_only.peak_kw)} kW. The upgrades and utility support are hypothetical.</p>
          <p><strong>Charging needs room to move.</strong> In {stress.pulse.windows.length} new simulations, BrownIn reduced utility relief during a {stress.pulse_minutes}-minute demand surge by {number(stress.pulse.reduction_pct)}% versus staggering. With three hours of sustained congestion, BrownIn saved {number(stress.sustained.charge_only.avoided_overload_kwh)} kWh.</p>
          <details><summary>When does BrownIn help most?</summary>
            <p>Both policies used the same upgrades and an extra {stress.added_kw_per_phase} kW per phase. All {number(stress.pulse.charge_only.avoided_overload_kwh)} kWh saved during the short surge came from {stress.pulse.windows_with_room} windows with forecast spare capacity later. Relief fell by {number(100 * stress.pulse.avoided_with_room_kwh / stress.pulse.baseline_with_room_kwh)}% across those windows. {stress.pulse.material_windows} windows saved at least 10% and 1 kWh each. Both policies met every deadline in both tests.</p>
          </details>
          <details><summary>Why do the existing chargers miss deadlines?</summary>
            <p>{model.device_limited_misses} misses occurred at the 75-minute deadline even at full charger power with unlimited grid capacity. Scheduling caused no additional misses. The higher rates were sized retrospectively for these windows.</p>
            <p>With upgrades, the initial shortage accounts for {number(upgrade.policies.charge_only.initial_fallback_kwh)} kWh, background demand for {number(upgrade.policies.charge_only.background_fallback_kwh)} kWh and uncontrolled charging for {number(upgrade.policies.charge_only.uncontrolled_fallback_kwh)} kWh. BrownIn can shift only the remaining managed charging.</p>
            <p>With existing chargers and adverse errors of ±2 kW per phase, BrownIn saved {number(replay.forecast_error_sensitivity.at(-1)!.adverse_corner_avoided_kwh)} kWh overall but needed more relief in {replay.forecast_error_sensitivity.at(-1)!.adverse_corner_windows_worse} windows.</p>
          </details>
          {event && <div className="division-event">
            <label>Inspect a window with existing chargers<select value={event.id} onChange={e => setCaseId(e.target.value)}>
              {replay.cases.map(row => <option key={row.id} value={row.id}>{row.id} · {row.profile}</option>)}
            </select></label>
            <ol>
              <li><strong>Constraint.</strong> Phase {'ABC'[event.phase % 3]} on transformer {Math.floor(event.phase / 3) + 1} requests {number(event.policies.guarded.initial_request_kw)} kW.</li>
              <li><strong>Operator decision.</strong> {event.policies.guarded.decision}. {number(event.policies.guarded.initial_residual_kw)} kW remains with the utility.
                {event.offline_homes > 0 && ` ${event.offline_homes} homes lost communication.`}
                {event.operator_abort_slot >= 0 && ' A simulated abort removes managed charging for the rest of the window.'}</li>
              <li><strong>Recharge and fallback.</strong> {event.policies.charge_only.shifted_homes} homes had charging shifted within modeled limits. {number(event.policies.charge_only.fallback_kwh)} kWh still requires independent relief. After one hour, {number(event.policies.charge_only.recovery_debt_kwh['1'])} kWh remains to recharge.</li>
              <li><strong>Settlement preview.</strong> {rupees(event.policies.charge_only.settlement.household_make_whole_rs)} in modeled make-whole payments across {event.policies.charge_only.settlement.homes_with_added_cost} homes with added costs. Minimum participant net after payment {rupees(event.policies.charge_only.settlement.worst_home_net_after_rs)}.</li>
            </ol>
          </div>}
          <p><button onClick={() => {
            const file = new Blob([JSON.stringify(replay, null, 2)], { type: 'application/json' });
            const link = document.createElement('a');
            link.href = URL.createObjectURL(file);
            link.download = 'brownin-portfolio-replay.json';
            link.click();
            window.setTimeout(() => URL.revokeObjectURL(link.href), 1000);
          }}>Download replay and receipt data</button></p>
          <p>Published household averages shape the synthetic loads. Domestic tariff slabs inform household bills. Utility relief costs remain unknown. <a href={replay.sources.load.url}>Prayas eMARC</a> · <a href={replay.sources.tariff.url}>Odisha tariff, p. 3</a></p>
          <small className="division-fingerprint">Local evidence fingerprint {replay.source_fingerprint.slice(0, 16)}</small>
        </section>
        <section id="division-approval" className="panel division-block">
          <h2>What would change the decision?</h2>
          <ol>
            <li><strong>Verify the network problem.</strong> TPSODL Bhanjanagar’s Panchabhuti feeder is a public metering lead. Obtain synchronized DT and phase traces and approved replacement or fallback costs. <a href={replay.sources.candidate.url}>TPSODL energy audit, p. 99</a></li>
            <li><strong>Verify compatible assets.</strong> Obtain an OEM-supported charging interface, written device approval, real deadlines and a quote. <a href={replay.sources.equipment.url}>Example OEM documentation</a></li>
            <li><strong>Check break-even against staggering.</strong> Compare measured avoided costs with the extra cost of BrownIn over the same service period. Include charger upgrades in both budgets and count shared costs once in the comparison.</li>
            <li><strong>Check pilot eligibility.</strong> A qualified utility can seek NISE pilot aid up to 60% of approved cost with a ₹5 crore cap per utility. Renewals sit outside pilot aid. <a href={business.sources.addendum}>Signed amendment</a> · <a href={business.sources.call}>Pilot requirements</a></li>
          </ol>
          <button onClick={openAudit}>Open event audit and replay <Icon name="right" /></button>
        </section>
    </main>
  </div>;
}
