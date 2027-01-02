import { Icon } from './Icon';
import { useLayoutEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import './Walkthrough.css';

export const stops = [
  ['Operations', '#feeder-overview', 'Why use home batteries?', 'When a feeder is short of power, participating homes can run their own backed appliances on battery. That reduces demand on the shared line without exporting electricity. The feeder overview separates required reduction, eligible power and confirmed simulated relief. Tonight’s plan contains the event controls.'],
  ['Operations', '#network-details', 'Why does location matter?', 'A feeder serves many homes. A shortage can affect the whole feeder or just one phase of a transformer. Compare mapped upper bounds, eligible power and the trial plan below. Homes on other phases cannot cover this phase’s gap. Keep F-12 selected for this walkthrough.'],
  ['Operations', '[data-tour="create"]', 'Create a plan', 'The default settings use a feeder shortage and sunny recovery. Choose Create / Propose Event. BrownIn checks consent, reserve and recent readings. Battery reserve is charge set aside for the household’s own needs.'],
  ['Operations', '[data-tour="approve"]', 'Review and approve', 'Compare requested power, proposed relief and selected homes before approving. A proposal that falls short can be refused. Approval switches backed appliances in the selected homes to simulated battery power.'],
  ['Operations', '[data-tour="step"]', 'Run one interval', 'Click Step +15 min. That advances the event clock by one interval. kW is power at a given time; kWh is energy over time. For example, 30 kW delivered for 15 minutes shifts 7.5 kWh.'],
  ['Operations', '[data-tour="delivery"]', 'Did the homes cover the gap?', 'Read Fully covered, Energy shifted and Remaining shortfall. The time figure counts only completed intervals that met the whole request. The remaining shortfall refers to the last completed interval, so it can differ from the current estimate after a device drops out.'],
  ['Operations', '[data-view="Households"]', 'Visit a household during the event', 'The event is still active. Open Households to see what participating homes can do while their backed circuits are on battery.'],
  ['Households', '#household-toolbar', 'Choose a participating home', 'Set Filter to Currently dispatched and select a household. The preview will show the chosen home, its event window and modeled reserve.'],
  ['Households', '#household-preview', 'Try the household opt-out', 'Check the home’s backed load and reserve. Choose Leave event or Reply 2 in the expanded message preview. The simulated relay returns to grid supply and the receipt shows any credited energy. Leave other homes participating so the gateway test can run.'],
  ['Households', '[data-view="Operations"]', 'Return to the active event', 'Open Operations. If you opted a home out, Confirmed now reflects that change. The delivery card still reports completed intervals.'],
  ['Operations', '[data-tour="alternatives"]', 'Why not delay appliances instead?', 'Try 30 kW of flexible appliance load. Compare it with idle backup and BrownIn over the same completed intervals. Appliance delay is an assumed alternative; its later restart is outside this comparison.'],
  ['Operations', '[data-tour="gateway-loss"]', 'What if a device loses contact?', 'Choose Inject Gateway Loss (15 devices) while the event is running. BrownIn releases the affected homes back to grid supply. You’ll inspect the resulting repair tickets later in Field Work.'],
  ['Operations', '[data-tour="utility-response"]', 'What if the utility needs another response?', 'Choose Compare response. To test a wider gap, add 5 kW to the first interval and set Response delay to 0 min. Still uncovered shows the gap after the hypothetical response. This comparison uses recorded intervals; it never dispatches anything.'],
  ['Operations', '[data-tour="close"]', 'Why reconnect in groups?', 'Click Close Event to reconnect the homes and settle simulated credits. A normal close stages reconnection to avoid switching everyone back at once. Emergency Abort ends participation immediately.'],
  ['Operations', '[data-tour="recovery"]', 'Why can recharge raise the peak?', 'Once homes reconnect, chargers add demand. Compare immediate, staggered and feeder-aware charging against the dashed limit. Slower charging can avoid adding to the peak, but batteries may take longer to recover. Battery debt is the energy they still need.'],
  ['Operations', '[data-tour="solar-lab"]', 'What changes when clouds arrive?', 'Click Compare solar scenarios in the open panel. Compare sunny and cloudy results for homes with and without panels. Rooftop surplus can charge a home directly. Assumed grid solar uses spare line capacity. This projection leaves saved charge unchanged.'],
  ['Operations', '[data-tour="second-shortage"]', 'What if there is another shortage?', 'Choose Compare second shortage. Try one hour of recharge, then try none. Compare the second shortfall and deadline misses against recharge peak. A policy can ease the first recharge peak while leaving less backup for the next request.'],
  ['Operations', '[data-tour="apply-charge"]', 'Save recharge for the next event', 'Choose a charging method and how much time to advance, then click Apply recharge. This step changes saved battery levels for the next event on this feeder. The comparison tools above just project what would happen.'],
  ['Operations', '[data-tour="outage-result"]', 'What would one home have left?', 'Choose a participating home. Compare its remaining backup minutes with ordinary backup, where the battery waited for an outage. Both estimates use the same appliance load and reserve. They apply to the selected home.'],
  ['Operations', '[data-tour="rotating-dispatch"]', 'Can homes recharge in time?', 'Choose Compare utility support. At 50% enrolment, the groups can cover 8.5 kW when the utility covers the rest. Try 25% enrolment and 30% gateway loss and run it again. Too few homes remain for the second request. Choose Test more utility support to see how much the remaining homes can safely offer.'],
  ['Operations', '[data-view="Field Work"]', 'Visit field operations', 'Open Field Work to see what an installer would check and what the operator recorded after the gateway fault.'],
  ['Field Work', '[data-tour="faults"]', 'Find the ticket from the gateway test', 'Choose Open job on a gateway-loss entry. Check the affected home, the fail-safe relay state and the repair target. The guide moves to that home’s checklist.'],
  ['Field Work', '[data-tour="commission"]', 'What needs checking before installation?', 'Mark a check and select Save checklist. Then choose Open event audit on the selected job to see the fault and the saved record. These checks are simulated.'],
  ['Audit & Limits', '#repair-audit', 'Trace the repair record', 'Find the gateway-loss release and the checklist save for the same home. The record confirms what happened in the simulation. Continue to verify the contribution receipts.'],
  ['Audit & Limits', '[data-tour="verify"]', 'Check the contribution records', 'Click Verify Hash Chain to check the consistency of stored contribution receipts.'],
  ['Audit & Limits', '[data-tour="receipts"]', 'Read the receipt result', 'Check whether the chain is valid and how many receipts were examined. The records show credited energy and minutes. They come from the simulation.'],
  ['Audit & Limits', '[data-tour="replay"]', 'Can we reproduce this event?', 'Click Verify replay. BrownIn repeats the saved actions in a separate simulation using the original starting state.'],
  ['Audit & Limits', '[data-tour="proof"]', 'Compare both runs', 'A match means the same inputs and actions reproduced these simulated results. Download the replay file if you want to recheck it later. Physical performance still needs independent tests.'],
  ['Audit & Limits', '[data-tour="business-case"]', 'What would repeated discharge cost?', 'Use Calculate illustrative economics in the dispatch stress test to compare modeled costs and payments. For the proposed software contract, open Division business case from the sidebar after this tour.'],
  ['Audit & Limits', '[data-tour="service-evidence"]', 'When should BrownIn decline?', 'In this separate feeder test, follow the four-hour curves to see why a one-hour deadline can rule out dispatch. Check enrolment and shortage sensitivity below to see when a smaller group can help.'],
  ['Audit & Limits', '[data-tour="pilot-path"]', 'What would a utility need before a pilot?', 'Start with authorized feeder data and a baseline, then independently test the specific equipment in a lab. A utility-approved pilot would need consent, metering, a fallback and clear stop criteria.'],
  ['Audit & Limits', '.limits', 'Understand the limits', 'The homes, controls and results are simulated. The evidence can show that a scenario is reproducible. Real safety, reliability and commercial value depend on field data and testing.'],
] as const;

export const tourActions = new Set<string>([
  '[data-tour="create"]', '[data-tour="approve"]', '[data-tour="step"]', '[data-tour="gateway-loss"]',
  '[data-tour="close"]', '[data-tour="apply-charge"]', '#household-toolbar', '[data-tour="faults"]', '[data-tour="commission"]',
  '[data-view="Field Work"]', '[data-view="Audit & Limits"]', '[data-tour="verify"]', '[data-tour="replay"]',
]);

export type TourView = typeof stops[number][0];

const extraDetails: Record<string, string> = {
  '[data-tour="service-evidence"]': '#service-evidence details:nth-of-type(1), #service-evidence details:nth-of-type(3)',
  '#household-preview': '.phone .household-detail:first-of-type',
  '.limits': '#limits details',
};

type Props = { index: number; hint?: string; action: boolean; busy: boolean; move: (offset: number) => void; exit: () => void };
export function Walkthrough({ index, hint, action, busy, move, exit }: Props) {
  const [view, selector, title, description] = stops[index];
  const card = useRef<HTMLElement>(null);
  const [placement, setPlacement] = useState<{ host: HTMLElement; target: HTMLElement | null }>();
  const navigation = selector.startsWith('[data-view=');
  const destination = navigation ? selector.slice(12, -2) : '';

  useLayoutEffect(() => {
    const workspace = document.getElementById('main');
    const host = document.createElement('div');
    host.className = 'tour-inline-host';

    const target = document.querySelector<HTMLElement>(selector);
    const visibleTarget = target?.hidden ? null : target;
    const reveal = new Set<HTMLDetailsElement>();
    for (let node = visibleTarget; node && node !== workspace; node = node.parentElement) {
      if (node instanceof HTMLDetailsElement) reveal.add(node);
    }
    const extra = extraDetails[selector];
    if (extra) document.querySelectorAll<HTMLDetailsElement>(extra).forEach(details => reveal.add(details));
    const opened = [...reveal].filter(details => !details.open);
    opened.forEach(details => { details.open = true; });

    const anchor = visibleTarget?.closest<HTMLElement>('#fault-injection, #proof, #receipts, #home-backup');
    const reference = visibleTarget?.closest('.ops-grid') ?? anchor ?? visibleTarget;
    if (navigation || !reference) workspace?.querySelector('.page-header')?.after(host);
    else reference.before(host);
    if (selector === '#household-preview') host.classList.add('tour-phone-host');

    visibleTarget?.classList.add('tour-target');
    setPlacement({ host, target: visibleTarget ?? null });
    return () => {
      host.remove();
      visibleTarget?.classList.remove('tour-target');
      opened.forEach(details => { details.open = false; });
    };
  }, [index, selector, navigation]);

  useLayoutEffect(() => {
    const panel = card.current;
    if (!panel || !placement?.host.contains(panel)) return;
    panel.scrollIntoView({ block: 'start', inline: 'nearest' });
    panel.focus({ preventScroll: true });
  }, [placement]);

  useLayoutEffect(() => {
    const escape = (event: KeyboardEvent) => { if (event.key === 'Escape') exit(); };
    window.addEventListener('keydown', escape);
    return () => window.removeEventListener('keydown', escape);
  }, [exit]);

  return placement ? createPortal(
    <aside className="tour-card" ref={card} tabIndex={-1} role="region" aria-label="Site walkthrough">
      <small>{view} · {index + 1} of {stops.length}</small>
      <button className="tour-exit" onClick={exit} aria-label="Exit walkthrough"><Icon name="close" /></button>
      <h2>{title}</h2><p>{description}</p>
      {(!placement.target && !navigation && !hint) && <p role="status">This section appears once the simulation has the required results.</p>}
      {hint && <p role="status">{hint}</p>}
      <div className="tour-actions">
        <button disabled={!index || busy} onClick={() => move(-1)}>Back</button>
        <button disabled={busy} onClick={() => move(1)}>{index === stops.length - 1 ? 'Finish walkthrough' :
          navigation ? `Open ${destination}` : action && !hint ? 'Skip step' : 'Next'}</button>
      </div>
    </aside>, placement.host) : null;
}
