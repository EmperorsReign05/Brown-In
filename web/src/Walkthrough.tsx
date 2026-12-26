import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import './Walkthrough.css';

export const stops = [
  ['Operations', '.summary-cards', 'Read the shortage', 'The shared line is short of power. Reduction needed is the gap. Safely available estimates what eligible homes can provide. Confirmed now is the simulated power actually switched to batteries.'],
  ['Operations', '.feeder-panel', 'Find the shared line', 'F-12 is a shared line serving many homes. Compare the shortage with eligible power. The phase table shows where a local shortage could remain.'],
  ['Operations', '[data-tour="create"]', 'Create a plan', 'Keep the sunny feeder scenario and choose Create / Propose Event. BrownIn checks consent, battery reserve and recent readings before selecting homes.'],
  ['Operations', '[data-tour="approve"]', 'Review the proposal', 'Check the proposed power and home count. Approve Event switches participating homes to battery power for their backed appliances.'],
  ['Operations', '[data-tour="step"]', 'Run one interval', 'Click Step +15 min. Fifteen minutes pass in the simulation. Homes use battery energy and BrownIn records how much power they supplied.'],
  ['Operations', '[data-tour="alternatives"]', 'Compare responses', 'Compare minutes covered and energy shifted. Try 30 kW of flexible load to see whether delaying appliances could cover the same shortage.'],
  ['Operations', '[data-tour="close"]', 'Reconnect the homes', 'Click Close Event to end the event and reconnect the homes. BrownIn records their simulated contributions and estimates how recharging might affect the line.'],
  ['Operations', '[data-tour="recovery"]', 'Compare recharge strategies', 'Compare minutes above the limit and energy still owed. The dashed line marks the feeder limit. Open solar-aware recharge to see how sunny and cloudy conditions change charging for homes with and without panels.'],
  ['Operations', '[data-tour="apply-charge"]', 'Give the batteries time to recharge', 'Choose a charging method and how much time passes. Click Apply recharge. This updates the saved battery levels for the next event.'],
  ['Operations', '[data-tour="outage-result"]', 'What if power fails again?', 'Select a home to compare its remaining backup with an idle battery. Try a second shortage to see how recharge timing affects readiness.'],
  ['Operations', '[data-view="Households"]', 'Meet a household', 'Click Households in the navigation to see who participated and why.'],
  ['Households', '.home-list tbody button', 'Choose a home', 'Click a household ID to open its preview.'],
  ['Households', '.phone', 'Read the household’s view', 'Check the battery level, eligibility reason and simulated credit. The household can skip participation. Equipment and reserve settings appear below.'],
  ['Households', '[data-view="Field Work"]', 'Visit field operations', 'Click Field Work to see the local agent’s work.'],
  ['Field Work', '[data-tour="commission"]', 'Check installation records', 'This simulated checklist represents work an installer would need to verify. Select a home to inspect its records.'],
  ['Field Work', '[data-tour="faults"]', 'Inspect repair tickets', 'A gateway failure creates a repair ticket. To try it, open Failure Theatre during an active event in Operations.'],
  ['Field Work', '[data-view="Audit & Limits"]', 'Inspect the evidence', 'Open Audit & Limits to replay the event and explore costs. The two-shortage experiment carries charge forward. The monthly comparison resets it.'],
  ['Audit & Limits', '[data-tour="verify"]', 'Check the receipts', 'Click Verify Hash Chain to check whether the stored contribution receipts have been altered.'],
  ['Audit & Limits', '[data-tour="receipts"]', 'Read the receipt result', 'The verification result reports how many receipts were checked and whether the chain is valid.'],
  ['Audit & Limits', '[data-tour="replay"]', 'Run the event again', 'Click Verify replay. BrownIn repeats the saved actions in a separate simulation.'],
  ['Audit & Limits', '[data-tour="proof"]', 'Compare both runs', 'Compare the original event with the new run. A match shows that the saved starting state and actions reproduce these simulated results. Download the file to check it later.'],
  ['Audit & Limits', '.limits', 'Understand the limits', 'The simulation uses synthetic data. Review the proposed lab and pilot checks above to see what still needs independent testing.'],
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
  const inline = [
    '.summary-cards', '.feeder-panel', '[data-tour="recovery"]',
    '[data-tour="alternatives"]', '[data-tour="commission"]',
    '[data-tour="outage-result"]', '[data-tour="faults"]',
    '[data-tour="receipts"]', '[data-tour="proof"]', '.limits',
  ].includes(selector) || (selector === '.phone' && narrow);
  const hasTarget = !!document.querySelector(selector);
  useLayoutEffect(() => {
    if (!inline || !hasTarget) {
      setInlineHost(null);
      return;
    }
    const target = document.querySelector<HTMLElement>(selector);
    if (!target) return;
    const host = document.createElement('div');
    host.className = 'tour-inline-host';
    target.before(host);
    setInlineHost(host);
    return () => { host.remove(); };
  }, [inline, selector, hasTarget]);
  useLayoutEffect(() => {
    const target = document.querySelector<HTMLElement>(selector);
    const panel = card.current;
    if (!panel) return;
    target?.classList.add('tour-target');
    if (inline && hasTarget) {
      if (!inlineHost?.contains(panel)) return;
      panel.scrollIntoView({ block: 'start', inline: 'nearest', behavior: 'instant' });
      panel.focus({ preventScroll: true });
      return () => { target?.classList.remove('tour-target'); };
    }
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
  }, [index, selector, action, inline, inlineHost, hasTarget]);
  useLayoutEffect(() => {
    const escape = (event: KeyboardEvent) => { if (event.key === 'Escape') exit(); };
    window.addEventListener('keydown', escape);
    return () => window.removeEventListener('keydown', escape);
  }, [exit]);
  const content = <aside className={`tour-card${inline && hasTarget ? ' tour-card-inline' : ''}`} ref={card} tabIndex={-1} role="region" aria-label="Site walkthrough" style={inline && hasTarget ? undefined : position}>
    <small>{view} · {index + 1} of {stops.length}</small>
    <button className="tour-exit" onClick={exit} aria-label="Exit walkthrough">×</button>
    <h2>{title}</h2><p>{description}</p>{!hasTarget && !hint && <p role="status">Complete the event to see this section, or continue.</p>}{hint && <p role="status">{hint}</p>}
    <div><button disabled={!index || busy} onClick={() => move(-1)}>Back</button>
      <button disabled={busy} onClick={() => move(1)}>{index === stops.length - 1 ? 'Finish walkthrough' : action && !hint ? 'Skip step' : 'Next'}</button></div>
  </aside>;
  return inline && hasTarget ? (inlineHost ? createPortal(content, inlineHost) : null) : content;
}
