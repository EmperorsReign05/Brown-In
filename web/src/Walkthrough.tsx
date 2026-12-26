import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import './Walkthrough.css';

export const stops = [
  ['Operations', '.summary-cards', 'Read the shortage', 'The shared line is short of power. Reduction needed is the gap. Safely available estimates what eligible homes can provide. Confirmed now is the simulated power actually switched to batteries.'],
  ['Operations', '.feeder-panel', 'Find the shared line', 'A feeder is a shared electricity line between substations and local transformers. The diagram above shows its place in the network. F-12 is the demonstration neighbourhood. Below, choose a synthetic transformer in event setup. The phase table separates the mapped upper bound from eligible power, trial plan power and the remaining shortfall. Choose a phase in the example to see an eligibility-based trial plan. The current event also shows an estimated phase breakdown from saved synthetic mappings. These estimates are not phase measurements. The event controls also offer a phase-specific simulated event.'],
  ['Operations', '[data-tour="create"]', 'Create a plan', 'Choose the feeder shortage and sunny daytime scenario, then click Create / Propose Event. A separate option targets the selected synthetic transformer and phase; homes on another transformer cannot contribute to that target. Optional caps limit total active household load and the load added per recruitment wave. A plan is refused if its first wave cannot cover the request within those caps. These are simulated assumptions, not physical ramp limits. Saved equipment checks and illustrative battery profiles can also be enabled. Optional age and temperature capacity factors apply to all homes in that simulated event; they are assumptions, not measured battery health. BrownIn checks consent, backup and recent, plausible telemetry; unknown, future-dated or stale readings are excluded from this simulated plan.'],
  ['Operations', '[data-tour="approve"]', 'Review the proposal', 'Read the proposed power and number of homes. Click Approve Event. The command evidence below separates simulated commands, acknowledgements and reported relay states; no measured feeder reduction is available. Participating homes now run their backed appliances from their batteries in the simulation.'],
  ['Operations', '[data-tour="step"]', 'Run one interval', 'Click Step +15 min. Fifteen minutes pass in the simulation. Homes use battery energy and BrownIn records how much power they supplied.'],
  ['Operations', '[data-tour="alternatives"]', 'Compare responses', 'The event delivery card above shows minutes fully covered and energy shifted. Here, compare BrownIn with idle batteries and an assumed amount of appliances that could be delayed. Try entering 30 kW. Above, the utility response example lets you change the assumed shortage for each interval and explore delayed backup with an optional response ramp. It does not dispatch a real response or change the event.'],
  ['Operations', '[data-tour="close"]', 'Reconnect the homes', 'Click Close Event to end the event and reconnect the homes. BrownIn records their simulated contributions and estimates how recharging might affect the line.'],
  ['Operations', '[data-tour="recovery"]', 'Compare recharge strategies', 'Batteries must be refilled. Compare all-at-once charging, four staggered groups and charging within spare capacity. For feeder events the dashed line is the feeder limit. Phase events show a table of phase peaks. The table shows minutes above the limit and energy still owed. If homes have saved deadlines, compare which policies restore their batteries on time. Expand the solar-surplus scenario to compare sunny, cloudy and lower-forecast assumptions. Its separate one-home example compares rooftop and grid charging; enter zero rooftop surplus for a home without panels.'],
  ['Operations', '[data-tour="apply-charge"]', 'Give the batteries time to recharge', 'Choose a charging method and how much time passes. Click Apply recharge. This updates the saved battery levels for the next event.'],
  ['Operations', '[data-tour="outage-result"]', 'What if power fails again?', 'The sunny case assumes extra solar on the grid from noon to 2 pm. See how much charging falls in that window, then select a home to compare its remaining backup with an idle battery. The separate second-shortage comparison carries simulated battery charge through two recharge options.'],
  ['Operations', '[data-view="Households"]', 'Meet a household', 'Click Households in the navigation to see who participated and why.'],
  ['Households', '.home-list tbody button', 'Choose a home', 'Click a household ID to open its preview.'],
  ['Households', '.phone', 'Read the household’s view', 'This is a simulated household view. It shows the battery level, why the home was included or excluded, its credit, and its choice to skip. Below, review the selected home’s equipment scenario and compare illustrative battery profiles. You can save a recharge deadline here before creating a new event. Saved equipment checks are optional and never validate real devices. Change the assumed charge uncertainty and wear cost to explore their effect without changing household data or the event.'],
  ['Households', '[data-view="Field Work"]', 'Visit field operations', 'Click Field Work to see the local agent’s work.'],
  ['Field Work', '[data-tour="commission"]', 'Check installation records', 'This simulated checklist represents work an installer would need to verify. Select a home to inspect its records.'],
  ['Field Work', '[data-tour="faults"]', 'Inspect repair tickets', 'Simulated gateway failures create tickets here. An empty queue means there are no recorded tickets. In Operations, Failure Theatre can remove a charge reading, invalidate a battery capacity, withdraw consent or mark medical protection; the next step or close releases that home in the simulation. An invalid capacity fault is available when frozen battery profiles are off.'],
  ['Field Work', '[data-view="Audit & Limits"]', 'Inspect the evidence', 'Click Audit & Limits to review the event record, explore illustrative program-size economics and vary installation, operating, electricity or wear costs and compare a reproducible continuous two-shortage matrix, including simulated mid-event gateway loss, and a chart that follows battery debt through both shortages and a selectable recharge window. Try a shorter window and simulated gateway failures to explore readiness. The monthly comparison resets battery charge at each event.'],
  ['Audit & Limits', '[data-tour="verify"]', 'Check the receipts', 'Click Verify Hash Chain to check whether the stored contribution receipts have been altered.'],
  ['Audit & Limits', '[data-tour="receipts"]', 'Read the receipt result', 'The verification result reports how many receipts were checked and whether the chain is valid.'],
  ['Audit & Limits', '[data-tour="replay"]', 'Run the event again', 'Click Verify replay. BrownIn repeats the saved actions in a separate simulation.'],
  ['Audit & Limits', '[data-tour="proof"]', 'Compare both runs', 'Compare the original event with the new run. A match shows that the saved starting state and actions reproduce these simulated results. Download the file to check it later.'],
  ['Audit & Limits', '.limits', 'Understand the limits', 'The software uses synthetic data. The proposed path above sets out who would study the use case, test an approved interface in a lab and decide whether a consent-based pilot should proceed. Its evidence and stop conditions are not completed approvals.'],
] as const;
export type TourView = typeof stops[number][0];

type Props = { index: number; hint?: string; action: boolean; busy: boolean; move: (offset: number) => void; exit: () => void };
export function Walkthrough({ index, hint, action, busy, move, exit }: Props) {
  const [view, selector, title, description] = stops[index];
  const card = useRef<HTMLElement>(null);
  const [position, setPosition] = useState({ left: 12, top: 12 });
  const [inlineHost, setInlineHost] = useState<HTMLElement | null>(null);
  const [narrow, setNarrow] = useState(() => window.matchMedia('(max-width: 850px)').matches);
  useEffect(() => {
    const query = window.matchMedia('(max-width: 850px)');
    const update = () => setNarrow(query.matches);
    query.addEventListener('change', update);
    return () => query.removeEventListener('change', update);
  }, []);
  const inline = (['[data-tour="recovery"]', '[data-tour="alternatives"]', '[data-tour="commission"]'].includes(selector)
    || (selector === '.phone' && narrow)) && !!document.querySelector(selector);
  useLayoutEffect(() => {
    if (!inline) {
      setInlineHost(null);
      return;
    }
    const target = document.querySelector<HTMLElement>(selector);
    if (!target) return;
    const host = document.createElement('div');
    host.className = 'tour-inline-host';
    if (selector === '.phone') target.before(host);
    else target.prepend(host);
    setInlineHost(host);
    return () => { host.remove(); };
  }, [inline, selector]);
  useLayoutEffect(() => {
    const target = document.querySelector<HTMLElement>(selector);
    const panel = card.current;
    if (!panel) return;
    target?.classList.add('tour-target');
    if (inline) {
      panel.scrollIntoView({ block: 'start', inline: 'nearest' });
      panel.focus({ preventScroll: true });
      return () => { target?.classList.remove('tour-target'); };
    }
    target?.scrollIntoView({ block: 'center', inline: 'nearest' });
    const place = () => {
      const rect = target?.getBoundingClientRect();
      const { width, height } = panel.getBoundingClientRect();
      const gap = 12;
      let left = rect?.left ?? gap;
      let top = (rect?.bottom ?? 0) + gap;
      if (selector === '.phone' && rect && rect.left >= width + 2 * gap) {
        left = rect.left - width - gap;
        top = Math.max(gap, rect.top);
      } else if (rect && rect.right + width + 2 * gap <= innerWidth) {
        left = rect.right + gap;
        top = rect.top;
      } else if (rect && top + height > innerHeight && rect.top > height + gap) {
        top = rect.top - height - gap;
      }
      setPosition({ left: Math.max(gap, Math.min(left, innerWidth - width - gap)),
        top: Math.max(gap, Math.min(top, innerHeight - height - gap)) });
    };
    place();
    panel.focus({ preventScroll: true });
    if (action && target?.matches('button:enabled')) target.focus({ preventScroll: true });
    const observer = new ResizeObserver(place);
    observer.observe(panel);
    if (target) observer.observe(target);
    window.addEventListener('scroll', place, true);
    window.addEventListener('resize', place);
    return () => {
      target?.classList.remove('tour-target');
      observer.disconnect();
      window.removeEventListener('scroll', place, true);
      window.removeEventListener('resize', place);
    };
  }, [index, selector, action, inline, inlineHost]);
  useLayoutEffect(() => {
    const escape = (event: KeyboardEvent) => { if (event.key === 'Escape') exit(); };
    window.addEventListener('keydown', escape);
    return () => window.removeEventListener('keydown', escape);
  }, [exit]);
  const content = <aside className={`tour-card${inline ? ' tour-card-inline' : ''}`} ref={card} tabIndex={-1} role="region" aria-label="Site walkthrough" style={inline ? undefined : position}>
    <small>{view} · {index + 1} of {stops.length}</small>
    <button className="tour-exit" onClick={exit} aria-label="Exit walkthrough">×</button>
    <h2>{title}</h2><p>{description}</p>{!document.querySelector(selector) && <p role="status">This section is not available yet. Complete the earlier event steps to see it, or continue the walkthrough.</p>}{hint && <p role="status">{hint}</p>}
    <div><button disabled={!index || busy} onClick={() => move(-1)}>Back</button>
      <button disabled={busy} onClick={() => move(1)}>{index === stops.length - 1 ? 'Finish walkthrough' : action && !hint ? 'Skip step' : 'Next'}</button></div>
  </aside>;
  return inline ? (inlineHost ? createPortal(content, inlineHost) : null) : content;
}
