import { useEffect, useRef, useState } from 'react';
import { ProductHeader } from './ProductHeader';

const groups = [
  ['Grid', [
    ['DISCOM', 'The distribution utility that delivers electricity to customers.', 'The DISCOM would commission the pilot and retain control of the feeder.'],
    ['Feeder', 'A power line serving a group of streets or neighbourhoods.', 'Operations selects a synthetic feeder before creating a request.'],
    ['Distribution transformer', 'Equipment that lowers distribution voltage for nearby homes.', 'Relief on one transformer phase may leave another phase’s shortage unchanged.'],
    ['kW, kWh and kVA', 'kW is real power, kWh is energy over time, and kVA measures apparent power.', '30 kW for 15 minutes is 7.5 kWh. The simulation checks kW limits. Real transformer studies also need kVA and power factor.'],
    ['Loading and demand flexibility', 'Loading describes how much demand equipment carries. Flexibility moves some of that demand in time.', 'Compatible chargers can wait for spare capacity when backup needs permit.'],
    ['Rebound peak', 'A surge when postponed equipment starts drawing power again.', 'The recharge comparison checks whether returning batteries to charge creates a second peak.'],
    ['Brownout and outage', 'A brownout is reduced voltage. An outage interrupts the supply.', 'A simulated demand shortfall alone establishes neither a voltage drop nor a real interruption.'],
  ]],
  ['Battery', [
    ['State of charge (SOC) and depth of discharge', 'SOC is the fraction of capacity remaining. Depth of discharge is the fraction used.', 'BrownIn tracks simulated charge and limits how far homes draw down their batteries.'],
    ['Reserve', 'Charge kept for a household’s own backup needs.', 'BrownIn excludes homes that would cross their reserve under the simulated request.'],
    ['Recharge debt and deadline', 'Recharge debt is battery energy still to replace. A deadline is when it must be restored.', 'A miss occurs when a home still owes energy at its saved deadline. Cases without a deadline are unassessed.'],
    ['Round-trip efficiency and recharge limits', 'Charging and discharging lose energy. The charger and network also limit how fast power can flow.', 'Grid energy to refill a battery can exceed what it delivered to appliances.'],
  ]],
  ['Control and comparison', [
    ['Baseline and counterfactual', 'A baseline is the reference policy. A counterfactual asks what would happen under an alternative.', 'The matched replay compares BrownIn against staggering with the same homes, equipment and deadlines.'],
    ['Ordinary, staggered and feeder-aware charging', 'Ordinary charging starts on reconnection. Staggering delays groups. Feeder-aware charging checks remaining network capacity.', 'The Division replay compares feeder-aware scheduling with an already tuned stagger.'],
    ['Firm capacity and fallback', 'Firm capacity is dependable power for a specified duration and conditions. Fallback is the utility’s separate response when help falls short.', 'BrownIn reports residual shortfalls. The demo establishes no contracted firm capacity.'],
    ['Gateway acknowledgment', 'A device reports that it received a command.', 'The simulator waits for an emulated relay contact before counting a home toward confirmed relief.'],
  ]],
  ['Business', [
    ['DERMS', 'Software that coordinates distributed energy resources such as batteries, rooftop solar and flexible loads.', 'BrownIn could supply a scheduling component within a utility’s wider system.'],
    ['Avoided infrastructure cost and demand charges', 'An avoided or delayed upgrade can save the utility money. A demand charge bills a customer for demand under its tariff.', 'Price only incremental savings attributable to BrownIn, using the right account and comparator.'],
    ['NPV and break-even', 'Net present value compares future costs and benefits in today’s rupees. At break-even they balance.', 'The Division screen compares the pilot and five renewal years, then isolates renewal-only pricing.'],
    ['Value of lost load (VoLL)', 'An estimate of the harm from unserved electricity.', 'It can inform a welfare study. The pricing model requires cash benefits or avoided costs the buyer can substantiate.'],
    ['Payments, resource costs and funding', 'A fee or credit transfers money. Equipment and labour consume resources. A grant offsets eligible spending.', 'A pilot grant would go to the utility. Vendor revenue is based on invoices under a contract.'],
  ]],
  ['Evidence', [
    ['Measured, published, simulated and illustrative', 'Measured values come from observations. Published evidence is an attributable source. Simulations are model results. Illustrative values are assumptions for testing.', 'Prayas publishes household averages. BrownIn uses them to shape synthetic profiles, and its assumed utility value is editable.'],
    ['Matched replay and deterministic seeds', 'A matched test gives policies the same inputs. A seed makes the synthetic draws repeatable.', 'The Division comparison keeps the same equipment and deadlines for both policies.'],
    ['Audited receipt and provenance', 'A receipt records a contribution. Provenance identifies the inputs, source and revision behind a result.', 'The receipt chain checks stored demo credits. A matching fingerprint identifies the software release used for the calculation.'],
  ]],
] as const;

export function Concepts({home, openConsole, embedded = false}: {
  home: () => void; openConsole?: () => void; embedded?: boolean;
}) {
  const [query, setQuery] = useState('');
  const title = useRef<HTMLHeadingElement>(null);
  useEffect(() => { title.current?.focus({preventScroll: true}); }, []);
  const terms = query.toLowerCase().trim().split(/\s+/);
  const visible = groups.map(([name, items]) => ({
    name, items: items.filter(item => terms.every(term => [name, ...item].join(' ').toLowerCase().includes(term))),
  })).filter(group => group.items.length);
  return <div className="concepts-page">
    {!embedded && <ProductHeader home={home}><button className="product-link" onClick={openConsole}>Operations console</button></ProductHeader>}
    <main className="concepts-main">
      <header><h1 ref={title} tabIndex={-1}>Help &amp; Concepts</h1>
        <p>Plain-language definitions for the console and business case.</p>
        <label>Search concepts<input type="search" value={query} placeholder="Try kWh, battery reserve or NPV" onChange={event => setQuery(event.target.value)} /></label>
      </header>
      <p role="status">{visible.reduce((count, group) => count + group.items.length, 0)} concepts found</p>
      {visible.map(group => <section key={group.name} className="panel concepts-group">
        <h2>{group.name}</h2>
        <dl>{group.items.map(([term, definition, example]) => <div key={term}>
          <dt>{term}</dt><dd>{definition}<span>{example}</span></dd>
        </div>)}</dl>
      </section>)}
    </main>
  </div>;
}
