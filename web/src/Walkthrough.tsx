import { useLayoutEffect, useRef, useState } from 'react';
import './Walkthrough.css';

export const stops = [
  ['Operations', '.summary-cards', 'Read the shortage', 'Compare the reduction needed with the power available from eligible batteries. Confirmed power is measured separately.'],
  ['Operations', '.feeder-panel', 'Find the shared line', 'Each feeder serves a group of homes. The selected feeder supplies the numbers for this walkthrough.'],
  ['Operations', '[data-tour="create"]', 'Create a plan', 'Choose a daytime shortage with sunny or cloudy recovery, then click Create / Propose Event to check eligible homes.'],
  ['Operations', '[data-tour="approve"]', 'Review the proposal', 'Read the proposed home count and expected reduction above this button. Click Approve Event to start participation.'],
  ['Operations', '[data-tour="step"]', 'Run one interval', 'Click Step +15 min to simulate battery use and update the confirmed reduction.'],
  ['Operations', '[data-tour="delivery"]', 'Check the last interval', 'Read the minutes fully covered and the energy shifted so far. Remaining shortfall shows how many kW were still missing in the last completed interval. A dash means no interval result is available.'],
  ['Operations', '[data-tour="close"]', 'Reconnect the homes', 'Click Close Event to finish participation, model recharging and settle delivered energy.'],
  ['Operations', '[data-tour="recovery"]', 'Compare recharge strategies', 'Read the battery energy owed. Compare minutes above the feeder limit and energy still owed after four hours for immediate, staggered and feeder-aware charging. For a daytime event, read the sunny and cloudy comparison. How much charging falls inside the assumed noon solar window?'],
  ['Operations', '[data-tour="apply-charge"]', 'Give the batteries time to recharge', 'Choose a policy and duration above the button. Click Apply recharge to save the simulated charge each home actually received.'],
  ['Operations', '[data-tour="outage-result"]', 'What if power fails again?', 'Read the grid energy drawn inside and outside the surplus window. Choose a participating home and compare its backup minutes after helping the feeder with the minutes it would have had if its battery had stayed idle. Both use the same appliance load and reserve.'],
  ['Operations', '[data-view="Households"]', 'Meet a household', 'Click Households in the navigation to see who participated and why.'],
  ['Households', '.home-list tbody button', 'Choose a home', 'Click a household ID to open its preview.'],
  ['Households', '.phone', 'Read the household’s view', 'Inspect battery charge, the participation explanation and the option to skip.'],
  ['Households', '[data-view="Field Work"]', 'Visit field operations', 'Click Field Work to see the local agent’s work.'],
  ['Field Work', '[data-tour="commission"]', 'Check installation records', 'The checklist records the installation checks for a selected household.'],
  ['Field Work', '[data-tour="faults"]', 'Inspect repair tickets', 'Simulated gateway failures create tickets here. An empty queue means there are no recorded tickets.'],
  ['Field Work', '[data-view="Audit & Limits"]', 'Inspect the evidence', 'Click Audit & Limits to review the event record.'],
  ['Audit & Limits', '[data-tour="verify"]', 'Check the receipts', 'Click Verify Hash Chain to check the stored energy receipts.'],
  ['Audit & Limits', '[data-tour="receipts"]', 'Read the receipt result', 'The verification result reports how many receipts were checked and whether the chain is valid.'],
  ['Audit & Limits', '[data-tour="replay"]', 'Run the event again', 'Click Verify replay. BrownIn repeats the saved actions in a separate simulation.'],
  ['Audit & Limits', '[data-tour="proof"]', 'Compare both runs', 'Read the original and replay columns. A match means the simulation reproduced the delivery, recharge and household receipts. Download the replay file to repeat the check later.'],
  ['Audit & Limits', '.limits', 'Understand the limits', 'The software uses synthetic data. Review what still needs hardware testing and field measurements.'],
] as const;
export type TourView = typeof stops[number][0];

type Props = { index: number; hint?: string; action: boolean; busy: boolean; move: (offset: number) => void; exit: () => void };
export function Walkthrough({ index, hint, action, busy, move, exit }: Props) {
  const [view, selector, title, description] = stops[index];
  const card = useRef<HTMLElement>(null);
  const [position, setPosition] = useState({ left: 12, top: 12 });
  useLayoutEffect(() => {
    const target = document.querySelector<HTMLElement>(selector);
    const panel = card.current;
    if (!panel) return;
    target?.classList.add('tour-target');
    target?.scrollIntoView({ block: 'center', inline: 'nearest' });
    const place = () => {
      const rect = target?.getBoundingClientRect();
      const { width, height } = panel.getBoundingClientRect();
      const gap = 12;
      let left = rect?.left ?? gap;
      let top = (rect?.bottom ?? 0) + gap;
      if (rect && rect.right + width + 2 * gap <= innerWidth) {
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
  }, [index, selector, action]);
  useLayoutEffect(() => {
    const escape = (event: KeyboardEvent) => { if (event.key === 'Escape') exit(); };
    window.addEventListener('keydown', escape);
    return () => window.removeEventListener('keydown', escape);
  }, [exit]);
  return <aside className="tour-card" ref={card} tabIndex={-1} role="region" aria-label="Site walkthrough" style={position}>
    <small>{view} · {index + 1} of {stops.length}</small>
    <button className="tour-exit" onClick={exit} aria-label="Exit walkthrough">×</button>
    <h2>{title}</h2><p>{description}</p>{hint && <p role="status">{hint}</p>}
    <div><button disabled={!index || busy} onClick={() => move(-1)}>Back</button>
      <button disabled={busy} onClick={() => move(1)}>{index === stops.length - 1 ? 'Finish walkthrough' : action && !hint ? 'Skip step' : 'Next'}</button></div>
  </aside>;
}
