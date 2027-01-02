import { requestWindow } from './OperationsOverview';
import './ReviewerFlows.css';

export type Participation = {
  event_id: string | null;
  state: 'none' | 'scheduled' | 'active' | 'completed';
  start: string | null;
  request_end: string | null;
  reserve_fraction: number | null;
  receipt: { kwh_shifted: number; credit: number } | null;
};

const copy = {
  none: ['No participation scheduled', 'भागीदारी तय नहीं है'],
  scheduled: ['Proposed for this home', 'इस घर के लिए प्रस्तावित'],
  active: ['Running on backup', 'बैटरी से बिजली मिल रही है'],
  completed: ['Participation ended', 'भागीदारी समाप्त'],
};

export function HouseholdEvent({ participation, hindi, protectedHome, skipped, disabled, backedKw, skip, unavailable }:
  { participation?: Participation; hindi: boolean; protectedHome: boolean; skipped: boolean; disabled: boolean;
    backedKw?: number; skip: () => void; unavailable: boolean }) {
  const tr = (en: string, hi: string) => hindi ? hi : en;
  const state = participation?.state ?? 'none';
  const number = (value: number) => value.toLocaleString(hindi ? 'hi-IN' : 'en-IN', { maximumFractionDigits: 3 });
  const notice = skipped
    ? tr('You skipped. Your household is out of this simulation’s dispatch.', 'आपने भाग नहीं लिया। आपका घर इस सिमुलेशन के डिस्पैच से बाहर है।')
    : protectedHome
      ? tr('This household stays out of dispatch.', 'यह घर डिस्पैच से बाहर रहता है।')
      : state === 'scheduled'
        ? tr('The operator must approve before your backed circuits switch.', 'आपके बैकअप सर्किट बदलने से पहले ऑपरेटर की मंज़ूरी चाहिए।')
        : state === 'active'
          ? tr('Your battery supplies the circuits connected to backup. You can opt out now.', 'आपकी बैटरी बैकअप से जुड़े सर्किट को बिजली दे रही है। आप अभी बाहर हो सकते हैं।')
          : state === 'completed'
            ? tr('Your relay returned to grid supply.', 'आपका रिले फिर से ग्रिड से जुड़ गया है।')
            : tr('Your battery stays available for your own backup.', 'आपकी बैटरी आपके अपने बैकअप के लिए उपलब्ध है।');
  return <>
    <section className="household-event" data-state={state} aria-live="polite">
      <h3>{skipped ? tr('Skipped', 'भाग नहीं लिया') : participation ? copy[state][hindi ? 1 : 0] :
        unavailable ? tr('Event status unavailable', 'इवेंट की स्थिति उपलब्ध नहीं है') : tr('Checking event status…', 'इवेंट की स्थिति देख रहे हैं…')}</h3>
      {(participation || skipped || protectedHome) && <p>{notice}</p>}
      {participation && state !== 'none' && <p>{participation.event_id} · {requestWindow(participation.start, participation.request_end)}</p>}
      {state !== 'none' && <small>
        {Number.isFinite(backedKw) && <>{tr('Modeled backed load', 'अनुमानित बैकअप लोड')} {number(backedKw!)} kW · </>}
        {participation?.reserve_fraction != null && <>{tr('Event reserve', 'इवेंट के लिए सुरक्षित चार्ज')} {number(participation.reserve_fraction * 100)}%</>}
      </small>}
      {participation?.receipt && <p className="household-settlement">
        {number(participation.receipt.kwh_shifted)} kWh × ₹8/kWh = <strong>₹{number(participation.receipt.credit)}</strong>
        {' '}{tr('simulated credit', 'सिमुलेटेड क्रेडिट')}
      </p>}
    </section>
    {!protectedHome && !skipped && <button className="primary" disabled={disabled} onClick={skip}>
      {state === 'active' ? tr('Leave event', 'इवेंट छोड़ें') : tr('Skip Tonight', 'आज भाग नहीं लेना')}
    </button>}
    <details className="household-detail">
      <summary>{tr('SMS / WhatsApp preview', 'SMS / WhatsApp पूर्वावलोकन')}</summary>
      <p>{notice}</p>
      {!skipped && !protectedHome && <button disabled={disabled} onClick={skip}>{tr('Reply 2 · Skip', 'जवाब 2 · भाग न लें')}</button>}
      <small>{tr('Demo reply only. No external message is sent.', 'यह केवल डेमो जवाब है। कोई बाहरी संदेश नहीं भेजा जाता।')}</small>
    </details>
    <details className="household-detail">
      <summary>{tr('Before you join', 'शामिल होने से पहले')}</summary>
      <p>{tr('Only compatible backup equipment and its connected circuits would take part after an installation check and your consent. Keep your essential backup by setting a reserve or selecting critical backup. Leave the event at any time with Skip. Ask the operator to withdraw programme consent. Medical protection stays in force.',
        'स्थापना की जाँच और आपकी सहमति के बाद केवल संगत बैकअप उपकरण और उनसे जुड़े सर्किट भाग लेंगे। आवश्यक बैकअप के लिए सुरक्षित चार्ज तय करें या महत्वपूर्ण बैकअप चुनें। किसी भी समय भाग लेना छोड़ सकते हैं। कार्यक्रम की सहमति वापस लेने के लिए ऑपरेटर से कहें। चिकित्सा सुरक्षा लागू रहती है।')}</p>
      <small>{tr('Simulation only. No phone number or signature is collected.', 'यह सिमुलेशन है। फ़ोन नंबर या हस्ताक्षर नहीं लिए जाते।')}</small>
    </details>
  </>;
}
