import { wakeApi } from './wakeApi';
import type { Replay } from './DivisionScreen';
import { Icon, type IconName } from './Icon';
import { useEffect, useRef, useState } from 'react';
import './Landing.css';
import { ProductHeader } from './ProductHeader';

type Props = { openConsole: () => void; startTour: () => void; startReview: () => void; startFailure: () => void; openEvidence: () => void; openDivision: () => void };

function BusinessPlan({openDivision}: {openDivision: () => void}) {
  const [replay, setReplay] = useState<Replay>();
  useEffect(() => {
    const base = import.meta.env.VITE_API_BASE_URL || import.meta.env.VITE_API_URL || 'http://localhost:8000';
    let active = true;
    void wakeApi(base)
      .then(() => import('./DivisionScreen'))
      .then(({readPortfolio}) => readPortfolio(base))
      .then(data => { if (active) setReplay(data); })
      .catch(() => { if (active) setReplay(undefined); });
    return () => { active = false; };
  }, []);
  const upgrade = replay?.recovery_upgrade;
  const result = upgrade?.policies.charge_only;
  return <section className="landing-plan" aria-labelledby="plan-heading">
    <h2 id="plan-heading">Who pays for smarter charging?</h2>
    <p>After a power cut, hundreds of batteries can start charging at once. BrownIn helps a distribution utility decide which homes can wait and which need to charge now.</p>
    <ol className="plan-flow">
      <li><Icon name="operations" /><h3>Utility commissions a pilot</h3>
        <p>Under the proposed contract, the utility pays BrownIn to connect its software to compatible chargers on busy feeders.</p></li>
      <li><Icon name="households" /><h3>BrownIn schedules charging</h3>
        <p>Homes opt in and specify their backup needs. BrownIn shifts flexible charging into quieter periods and protects recovery deadlines.</p></li>
      <li><Icon name="audit" /><h3>Utility checks the savings</h3>
        <p>The utility renews the software licence and support only if measured savings outweigh the extra cost over staggered charging.</p></li>
    </ol>
    <div className="plan-proof">
      <div>
        <h3>Why choose BrownIn over a timer?</h3>
        {replay && upgrade && result && result.total_missed_deadlines === 0 && upgrade.policies.staggered.total_missed_deadlines === 0 ? <p>Across {replay.settings.held_out_windows} simulations, BrownIn needed <strong>{result.avoided_overload_kwh.toFixed(2)} kWh less utility support</strong> than staggered charging. Both used the same {upgrade.affected_devices} modeled charger upgrades and met every deadline.</p>
          : <p>A timer spreads charging out. BrownIn checks how much room each part of the network has and moves charging only when homes can still recover on time.</p>}
      </div>
      <button onClick={openDivision}>Explore the business case <Icon name="right" /></button>
    </div>
  </section>;
}

function Explainer() {
  const dialog = useRef<HTMLDialogElement>(null);
  const player = useRef<HTMLVideoElement>(null);
  const [ended, setEnded] = useState(false);
  const [failed, setFailed] = useState(false);

  function watch() {
    const video = player.current!;
    dialog.current!.showModal();
    if (video.error) {
      setFailed(false);
      video.load();
    }
    // Keep native controls available if the browser requires a second tap.
    void video.play().catch(() => {});
  }

  return <>
    <button className="film-poster" onClick={watch} aria-haspopup="dialog"
      aria-label="Play How BrownIn works, 2 minutes 10 seconds">
      <img src="/brownin-poster.jpg" width="1920" height="1080" alt="" />
      <span className="film-title">
        <svg viewBox="0 0 44 44" width="44" height="44" aria-hidden="true">
          <circle cx="22" cy="22" r="22" fill="#ffc248" />
          <path d="M18 13 L32 22 L18 31 Z" fill="#103c32" />
        </svg>
        How BrownIn works <time dateTime="PT2M10S">2:10</time>
      </span>
    </button>
    <dialog className="film-player" ref={dialog} aria-label="How BrownIn works"
      onClose={() => player.current?.pause()}
      onClick={event => { if (event.target === dialog.current) dialog.current.close(); }}>
      <div className="film-toolbar">
        <strong>How BrownIn works</strong>
        <button onClick={() => dialog.current?.close()} aria-label="Close video"><Icon name="close" /></button>
      </div>
      <video ref={player} controls playsInline preload="none" poster="/brownin-poster.jpg"
        aria-label="BrownIn animated explainer" src="/brownin.mp4"
        onEnded={() => setEnded(true)} onPlay={() => setEnded(false)} onError={() => setFailed(true)}>
        <track kind="captions" label="English" srcLang="en" src="/brownin.en.vtt" />
      </video>
      {(ended || failed) && <div className="film-toolbar">
        <span>{failed ? 'Video unavailable.' : 'Try the simulation yourself.'}</span>
        <a href="#walkthroughs" onClick={() => dialog.current?.close()}>Walkthroughs <Icon name="down" /></a>
      </div>}
    </dialog>
  </>;
}

export function Landing({openConsole, startTour, startReview, startFailure, openEvidence, openDivision}: Props) {
  return <div className="landing">
    <ProductHeader home={() => window.scrollTo(0, 0)} current="Overview">
      <button className="product-link" onClick={openDivision}>Division business case</button>
      <button className="product-link" onClick={openConsole}>Operations console <Icon name="right" /></button>
    </ProductHeader>
    <main>
      <section className="landing-hero">
        <div>
          <span className="surface-label">Distribution grid simulation</span>
          <h1>Use home batteries to ease local power shortages.</h1>
          <p>Willing homes can briefly run appliances on battery power. BrownIn helps utilities coordinate their return to the grid to reduce the risk of a second peak.</p>
          <div className="landing-actions">
            <a className="primary landing-start" href="#walkthroughs" onClick={() => document.getElementById('workspace-routes')?.focus({ preventScroll: true })}>Walkthroughs <Icon name="down" /></a>
            <button className="landing-start" onClick={openConsole}>Open Console <Icon name="right" /></button>
          </div>
        </div>
        <Explainer />
      </section>
      <section id="walkthroughs" className="landing-workspace" aria-labelledby="workspace-routes">
        <h2 tabIndex={-1} id="workspace-routes">Choose a walkthrough</h2>
        <div className="landing-routes">
          {([
            ['quick', 'Quick walkthrough', 'Follow one shortage from the safety decision through recharge and replay.', 'Start Quick walkthrough', startReview],
            ['guide', 'Full walkthrough', 'Explore Operations, Households, Field Work and Audit with 30 in-console steps.', 'Start full walkthrough', startTour],
            ['failure', 'Failure walkthrough', 'Test how the simulator responds when a device loses contact, readings go stale or a home withdraws consent.', 'Start failure walkthrough', startFailure],
          ] satisfies [IconName, string, string, string, () => void][]).map(([icon, title, description, action, open]) => <article key={title}>
            <span className="landing-route-icon"><Icon name={icon} /></span>
            <h3>{title}</h3>
            <p>{description}</p>
            <button onClick={open}>{action} <Icon name="right" /></button>
          </article>)}
        </div>
      </section>
      <BusinessPlan openDivision={openDivision}/>
    </main>
    <footer className="landing-footer">
      <p>BrownIn uses synthetic households and emulated devices. Utility approval, verified equipment and independent field testing are required before deployment.</p>
      <button className="product-link" onClick={openEvidence}>Audit &amp; Limits <Icon name="right" /></button>
    </footer>
  </div>;
}
