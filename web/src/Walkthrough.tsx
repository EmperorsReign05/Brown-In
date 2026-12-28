import { Icon } from './Icon';
import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import './Walkthrough.css';

export const stops = [
  ['Operations', '.summary-cards', 'Why use home batteries?', 'When a feeder is short of power, participating homes can run their own backed appliances on battery. That reduces demand on the shared line without exporting electricity. Reduction needed is the gap in kW; safely available is an estimate, and confirmed now comes from simulated device reports.'],
  ['Operations', '.feeder-panel', 'Why does location matter?', 'A feeder serves many homes. A shortage can affect the whole feeder or just one phase of a transformer. Open Network and transformer phases to compare mapped, eligible and planned power. Homes on other phases cannot cover this phase’s gap. Keep F-12 selected for this walkthrough.'],
  ['Operations', '[data-tour="create"]', 'Create a plan', 'Keep Feeder shortage and sunny recovery selected, then choose Create / Propose Event. BrownIn checks consent, reserve and recent readings. Battery reserve is charge set aside for the household’s own needs.'],
  ['Operations', '[data-tour="approve"]', 'Review and approve', 'Compare requested power, proposed relief and selected homes before approving. A proposal that falls short can be refused. Approval switches backed appliances in the selected homes to simulated battery power.'],
  ['Operations', '[data-tour="step"]', 'Run one interval', 'Click Step +15 min. That advances the event clock by one interval. kW is power at a given time; kWh is energy over time. For example, 30 kW delivered for 15 minutes shifts 7.5 kWh.'],
  ['Operations', '[data-tour="delivery"]', 'Did the homes cover the gap?', 'Read Fully covered, Energy shifted and Remaining shortfall. The time figure counts only completed intervals that met the whole request. The remaining shortfall refers to the last completed interval, so it can differ from the current estimate after a device drops out.'],
  ['Operations', '[data-tour="alternatives"]', 'Why not delay appliances instead?', 'Try 30 kW of flexible appliance load. Compare it with idle backup and BrownIn over the same completed intervals. Appliance delay is an assumed alternative; its later restart is outside this comparison.'],
  ['Operations', '[data-tour="gateway-loss"]', 'What if a device loses contact?', 'Choose Inject Gateway Loss (15 devices) while the event is running. BrownIn releases the affected homes back to grid supply. You’ll inspect the resulting repair tickets later in Field Work.'],
  ['Operations', '[data-tour="utility-response"]', 'What if the utility needs another response?', 'Choose Compare response. To test a wider gap, add 5 kW to the first interval and set Response delay to 0 min. Still uncovered shows the gap after the hypothetical response. This comparison uses recorded intervals; it never dispatches anything.'],
  ['Operations', '[data-tour="close"]', 'Why reconnect in groups?', 'Click Close Event to reconnect the homes and settle simulated credits. A normal close stages reconnection to avoid switching everyone back at once. Emergency Abort ends participation immediately.'],
  ['Operations', '[data-tour="recovery"]', 'Why can recharge raise the peak?', 'Once homes reconnect, chargers add demand. Compare immediate, staggered and feeder-aware charging against the dashed limit. Slower charging can avoid adding to the peak, but batteries may take longer to recover. Battery debt is the energy they still need.'],
  ['Operations', '[data-tour="solar-lab"]', 'What changes when clouds arrive?', 'Click Compare solar scenarios in the open panel. Compare sunny and cloudy results for homes with and without panels. Rooftop surplus can charge a home directly. Assumed grid solar uses spare line capacity. This projection leaves saved charge unchanged.'],
  ['Operations', '[data-tour="second-shortage"]', 'What if there is another shortage?', 'Choose Compare second shortage. Try one hour of recharge, then try none. Compare the second shortfall and deadline misses against recharge peak. A policy can ease the first recharge peak while leaving less backup for the next request.'],
  ['Operations', '[data-tour="apply-charge"]', 'Save recharge for the next event', 'Choose a charging method and how much time to advance, then click Apply recharge. This step changes saved battery levels for the next event on this feeder. The comparison tools above just project what would happen.'],
  ['Operations', '[data-tour="outage-result"]', 'What would one home have left?', 'Choose a participating home. Compare its remaining backup minutes with ordinary backup, where the battery waited for an outage. Both estimates use the same appliance load and reserve. They apply to the selected home.'],
  ['Operations', '[data-tour="rotating-dispatch"]', 'Can homes recharge in time?', 'Choose Compare utility support. With help, rotating groups cover 8.5 kW. Try 25% enrolment and 30% gateway loss and run it again. Too few homes remain for the second request. Choose Test more utility support to see how much the remaining homes can safely offer.'],
  ['Operations', '[data-view="Households"]', 'See who can take part', 'Open Households to inspect who could participate and why other homes were excluded.'],
  ['Households', '.home-list tbody button', 'Choose a household', 'Click a household ID. You can filter by eligibility reason and compare a home that can participate with one that is protected or has too little reserve.'],
  ['Households', '.phone', 'Why would a household sign up?', 'The preview shows charge, eligibility, turns and simulated credit. Credits compensate the household for helping reduce demand. A household can skip, and medically protected homes are excluded. Equipment and reserve settings are below.'],
  ['Households', '[data-view="Field Work"]', 'Visit field operations', 'Open Field Work to see what an installer would check and what the operator recorded after the gateway fault.'],
  ['Field Work', '[data-tour="commission"]', 'What needs checking before installation?', 'Select a home to inspect its commissioning record. Mark any simulated checks you want to change, then click Save checklist once. Consent, circuit isolation and fail-safe operation would need independent checks on real equipment.'],
  ['Field Work', '[data-tour="faults"]', 'Find the ticket from the gateway test', 'Check the affected home, priority, fail-safe relay state and repair target. The ticket links the simulated failure to follow-up work for the local operator.'],
  ['Field Work', '[data-view="Audit & Limits"]', 'Inspect the evidence', 'Open Audit & Limits to see recorded contributions, repeat the event and explore what the service might cost.'],
  ['Audit & Limits', '[data-tour="verify"]', 'Check the contribution records', 'Click Verify Hash Chain to check the consistency of stored contribution receipts.'],
  ['Audit & Limits', '[data-tour="receipts"]', 'Read the receipt result', 'Check whether the chain is valid and how many receipts were examined. The records show credited energy and minutes. They come from the simulation.'],
  ['Audit & Limits', '[data-tour="replay"]', 'Can we reproduce this event?', 'Click Verify replay. BrownIn repeats the saved actions in a separate simulation using the original starting state.'],
  ['Audit & Limits', '[data-tour="proof"]', 'Compare both runs', 'A match means the same inputs and actions reproduced these simulated results. Download the replay file if you want to recheck it later. Physical performance still needs independent tests.'],
  ['Audit & Limits', '[data-tour="business-case"]', 'Who pays and when could it work?', 'Click Calculate illustrative economics, then compare the annual net for the DISCOM, the aggregator and households. Open Edit financial assumptions to test different costs. The Quick walkthrough also shows a separate case that uses existing equipment.'],
  ['Audit & Limits', '[data-tour="service-evidence"]', 'When should BrownIn decline?', 'Compare the four-hour recovery curves. Follow the one-hour deadline, then open the enrolment and cost comparisons. The smaller rotating offer needs the utility to cover the rest. These separate simulations leave your event unchanged.'],
  ['Audit & Limits', '[data-tour="pilot-path"]', 'What would a utility need before a pilot?', 'Start with authorized feeder data and a baseline, then independently test the specific equipment in a lab. A utility-approved pilot would need consent, metering, a fallback and clear stop criteria.'],
  ['Audit & Limits', '.limits', 'Understand the limits', 'The homes, controls and results are simulated. The evidence can show that a scenario is reproducible. Real safety, reliability and commercial value depend on field data and testing.'],
] as const;

export const tourActions = new Set<string>([
  '[data-tour="create"]', '[data-tour="approve"]', '[data-tour="step"]', '[data-tour="gateway-loss"]',
  '[data-tour="close"]', '[data-tour="apply-charge"]', '[data-view="Households"]', '.home-list tbody button',
  '[data-view="Field Work"]', '[data-view="Audit & Limits"]', '[data-tour="verify"]', '[data-tour="replay"]',
]);

export type TourView = typeof stops[number][0];

type Props = { index: number; hint?: string; action: boolean; busy: boolean; move: (offset: number) => void; exit: () => void };
export function Walkthrough({ index, hint, action, busy, move, exit }: Props) {
  const [view, selector, title, description] = stops[index];
  const card = useRef<HTMLElement>(null);
  const [position, setPosition] = useState({ left: 12, top: 12 });
  const [inlineHost, setInlineHost] = useState<HTMLElement | null>(null);
  const [target, setTarget] = useState<HTMLElement | null>(null);
  const [narrow, setNarrow] = useState(() => window.matchMedia('(max-width: 850px)').matches);
  useEffect(() => {
    const query = window.matchMedia('(max-width: 850px)');
    const update = () => setNarrow(query.matches);
    query.addEventListener('change', update);
    return () => query.removeEventListener('change', update);
  }, []);
  const inline = [
    '.summary-cards', '.feeder-panel', '[data-tour="recovery"]',
    '[data-tour="alternatives"]', '[data-tour="commission"]',
    '[data-tour="outage-result"]', '[data-tour="faults"]',
    '[data-tour="receipts"]', '[data-tour="proof"]', '.limits',
    '[data-tour="delivery"]', '[data-tour="utility-response"]', '[data-tour="solar-lab"]', '[data-tour="rotating-dispatch"]',
    '[data-tour="second-shortage"]', '[data-tour="business-case"]', '[data-tour="pilot-path"]', '[data-tour="service-evidence"]',
  ].includes(selector) || (selector === '.phone' && narrow);
  useLayoutEffect(() => {
    setTarget(document.querySelector<HTMLElement>(selector));
  });
  const hasTarget = target !== null;
  useLayoutEffect(() => {
    if (target instanceof HTMLDetailsElement && (selector === '[data-tour="solar-lab"]' || selector === '[data-tour="rotating-dispatch"]')) target.open = true;
  }, [selector, target]);
  useLayoutEffect(() => {
    if (!inline || !target) {
      setInlineHost(null);
      return;
    }
    const host = document.createElement('div');
    host.className = 'tour-inline-host';
    target.before(host);
    setInlineHost(host);
    return () => { host.remove(); };
  }, [inline, target]);
  useLayoutEffect(() => {
    const panel = card.current;
    if (!panel) return;
    if (inline && target) {
      if (!inlineHost?.contains(panel)) return;
      target.classList.add('tour-target');
      panel.scrollIntoView({ block: 'start', inline: 'nearest', behavior: 'instant' });
      panel.focus({ preventScroll: true });
      return () => { target.classList.remove('tour-target'); };
    }
    if (selector === '[data-tour="gateway-loss"]' && !hint) {
      const details = target?.closest('details');
      if (details) details.open = true;
    }
    target?.classList.add('tour-target');
    target?.scrollIntoView({ block: 'center', inline: 'nearest' });
    const place = () => {
      const rect = target?.getBoundingClientRect();
      const { width, height } = panel.getBoundingClientRect();
      const gap = 12;
      let left = rect?.left ?? (innerWidth - width) / 2;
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
  }, [index, selector, action, inline, inlineHost, target, hint]);
  useLayoutEffect(() => {
    const escape = (event: KeyboardEvent) => { if (event.key === 'Escape') exit(); };
    window.addEventListener('keydown', escape);
    return () => window.removeEventListener('keydown', escape);
  }, [exit]);
  const content = <aside className={`tour-card${inline && hasTarget ? ' tour-card-inline' : ''}`} ref={card} tabIndex={-1} role="region" aria-label="Site walkthrough" style={inline && hasTarget ? undefined : position}>
    <small>{view} · {index + 1} of {stops.length}</small>
    <button className="tour-exit" onClick={exit} aria-label="Exit walkthrough"><Icon name="close" /></button>
    <h2>{title}</h2><p>{description}</p>{!hasTarget && !hint && <p role="status">Complete the event to see this section, or continue.</p>}{hint && <p role="status">{hint}</p>}
    <div><button disabled={!index || busy} onClick={() => move(-1)}>Back</button>
      <button disabled={busy} onClick={() => move(1)}>{index === stops.length - 1 ? 'Finish walkthrough' : action && !hint ? 'Skip step' : 'Next'}</button></div>
  </aside>;
  return inline && hasTarget ? (inlineHost ? createPortal(content, inlineHost) : null) : content;
}
