import { wakeApi } from './wakeApi';
import React, { lazy, Suspense, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { Bar, BarChart, CartesianGrid, ComposedChart, Legend, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import './App.css';
import { FailureWalkthrough } from './FailureWalkthrough';
import { ReviewerTour } from './ReviewerTour';
import { Landing } from './Landing';
import { ServiceEvidence } from './ServiceEvidence';
import { RotatingDispatch } from './RotatingDispatch';
import { Icon, type IconName } from './Icon';
import { Concepts } from './Concepts';
import { BrownInBrand } from './ProductHeader';
import './Product.css';
import { EventHistory, OperationsChart, requestWindow, type HistoryEvent } from './OperationsOverview';
import { HouseholdEvent, type Participation } from './HouseholdEvent';
import { stops, tourActions, Walkthrough } from './Walkthrough';

const API = import.meta.env.VITE_API_BASE_URL || import.meta.env.VITE_API_URL || 'http://localhost:8000';
const DivisionScreen = lazy(() => import('./DivisionScreen').then(module => ({ default: module.DivisionScreen })));
type Data = Record<string, any>;
type View = 'Operations' | 'Households' | 'Field Work' | 'Audit & Limits';
const views: View[] = ['Operations', 'Households', 'Field Work', 'Audit & Limits'];
const viewIcons: Record<View, IconName> = { Operations: 'operations', Households: 'households', 'Field Work': 'field', 'Audit & Limits': 'audit' };
const reasons: Record<string, [string, string]> = {
  CRITICAL_BACKUP: ['You have kept this battery for critical backup. It is excluded from dispatch.', 'यह बैटरी ज़रूरी बैकअप के लिए आरक्षित है। इसे कार्यक्रम में शामिल नहीं किया जाएगा।'],
  MEDICAL_PROTECTED: ['Medical protection is permanent. Your home cannot be dispatched.', 'चिकित्सा सुरक्षा स्थायी है। आपके घर को शामिल नहीं किया जा सकता।'],
  HOUSEHOLD_SKIPPED: ['You chose to skip. Your relay stays closed on grid supply.', 'आपने आज भाग नहीं लेने का निर्णय लिया है। आपका घर ग्रिड पर रहेगा।'],
  LOW_SOC_RESERVE: ['Battery reserve is too low after allowing for uncertainty and the event duration.', 'अनिश्चितता और अवधि को ध्यान में रखते हुए बैटरी का सुरक्षित भंडार कम है।'],
  TURN_CAP_REACHED: ['Your monthly participation limit has been reached.', 'इस महीने की भागीदारी सीमा पूरी हो चुकी है।'],
  WAVE_CAP: ['This home would exceed the assumed per-wave load cap.', 'इस घर से एक चरण की निर्धारित सीमा पार होगी।'],
  EVENT_CAP: ['This home would exceed the assumed event-wide power cap.', 'इस घर से घटना की निर्धारित सीमा पार होगी।'],
  BATTERY_DATA_INVALID: ['Battery charge or other required battery data is unknown or invalid.', 'बैटरी की जानकारी अज्ञात या अमान्य है।'],
  TELEMETRY_UNKNOWN: ['Battery telemetry is missing.', 'बैटरी की जानकारी उपलब्ध नहीं है।'],
  TELEMETRY_FUTURE: ['Battery telemetry has an inconsistent timestamp.', 'बैटरी की जानकारी का समय सही नहीं है।'],
  GATEWAY_OFFLINE: ['The simulated gateway is offline.', 'गेटवे ऑफ़लाइन है।'],
  STALE_TELEMETRY: ['Battery telemetry is out of date. We cannot safely include your home.', 'बैटरी की जानकारी पुरानी है। आपके घर को सुरक्षित रूप से शामिल नहीं कर सकते।'],
  NOT_ENROLLED: ['This home is not enrolled for dispatch.', 'यह घर डिस्पैच के लिए पंजीकृत नहीं है।'],
  BATTERY_POWER_LIMIT: ['The backed load exceeds this illustrative battery profile’s discharge limit.', 'बैकअप लोड बैटरी की अनुमानित सीमा से अधिक है।'],
  BATTERY_DETAILS_UNKNOWN: ['The simulated battery details are missing or invalid.', 'बैटरी की जानकारी अनुपलब्ध या अमान्य है।'],
  INVERTER_UNKNOWN_OR_INCOMPATIBLE: ['Inverter compatibility is unknown or marked incompatible in this simulation.', 'इन्वर्टर की अनुकूलता अज्ञात या असंगत है।'],
  RESERVE_UNKNOWN: ['No household reserve preference is recorded for this simulation.', 'घर की आरक्षित बैटरी वरीयता दर्ज नहीं है।'],
  PHASE_UNKNOWN: ['Your phase mapping is missing or unverified for this event.', '?? ????? ?? ??? ???? ??? ?? ??????? ?????? ?? ???????? ???? ???'],
  OTHER_TRANSFORMER: ['This home belongs to a different simulated transformer.', 'यह घर दूसरे सिम्युलेटेड ट्रांसफॉर्मर से जुड़ा है।'],
  OTHER_PHASE: ['Your backed load is not mapped to the target phase.', '???? ????? ??? ???? ??? ??? ?? ????? ???? ???'],
  NOT_NEEDED: ['Your home is eligible; enough power has already been selected.', 'आपका घर पात्र है; पर्याप्त बिजली पहले ही चुनी जा चुकी है।'],
  DISPATCHED: ['Your relay is confirmed open. The battery supplies your backed circuits.', 'आपका रिले खुला है। बैटरी आपके सुरक्षित सर्किट को बिजली दे रही है।'],
  ELIGIBLE: ['Your home passes the safety checks and can be considered for an event.', 'आपका घर सुरक्षा जाँच में पात्र है और भाग ले सकता है।'],
};
const filters = [['All', ''], ['Currently dispatched', 'DISPATCHED'], ['Medical', 'MEDICAL_PROTECTED'], ['Low SOC', 'LOW_SOC_RESERVE'], ['Skipped', 'HOUSEHOLD_SKIPPED'], ['Stale', 'STALE_TELEMETRY'], ['Turn cap', 'TURN_CAP_REACHED']];
const commissioning = [['consent', 'Consent recorded'], ['isolation', 'Circuit isolation checked'], ['relay_test', 'Fail-safe relay tested'], ['battery_check', 'Battery condition checked'], ['signoff', 'Commissioning signed off']];
const number = (n: number | undefined, digits = 1) => n == null ? '—' : n.toLocaleString('en-IN', { maximumFractionDigits: digits });
const validCharge = (value: unknown): value is number => typeof value === 'number' && Number.isFinite(value) && value >= 0 && value <= 1;
const chargeLabel = (value: unknown, hindi = false) => validCharge(value) ? `${number(value * 100)}%` : hindi ? 'अज्ञात' : 'Unknown';
const expiredSessionMessage = 'This demo session expired. Start a fresh demo to continue.';
let sessionPromise: Promise<string | null> | null = null;
let sessionExpired = false;
let restoredDemo = false;
function demoSession(): Promise<string | null> {
  if (!sessionPromise) sessionPromise = (async () => {
    const health = await wakeApi(API);
    if (!health.isolated_demo) return null;
    let saved: string | null = null;
    try { saved=sessionStorage.getItem('brownin-demo-session'); } catch { /* Use in-memory session. */ }
    if (saved) {
      const check = await fetch(`${API}/healthz`, {
        headers: {'X-BrownIn-Session': saved},
        cache: 'no-store',
        signal: AbortSignal.timeout(60000),
      });
      if (check.status === 410) {
        try { sessionStorage.removeItem('brownin-demo-session'); } catch { /* Storage optional. */ }
        restoredDemo = true;
      } else {
        if (!check.ok) throw new Error('Could not verify the demo session.');
        return saved;
      }
    }
    const response=await fetch(`${API}/demo/session`, {method:'POST',signal:AbortSignal.timeout(60000)});
    if (response.status === 503) return null; // Shared public fallback remains read-only.
    if (!response.ok) throw new Error('Unable to start the private demo. Try again shortly.');
    const created=await response.json();
    try { sessionStorage.setItem('brownin-demo-session',created.session); } catch { /* In-memory session remains usable. */ }
    return created.session as string;
  })().catch(error => { sessionPromise=null; throw error; });
  return sessionPromise;
}
function clearDemoSession() {
  try { sessionStorage.removeItem('brownin-demo-session'); } catch { /* Storage optional. */ }
  sessionPromise=null;
  sessionExpired=false;
}
function restartDemo() {
  clearDemoSession();
  window.location.reload();
}
async function api(path: string, body?: Data, token?: string) {
  if (sessionExpired) throw new Error(expiredSessionMessage);
  let response: Response;
  const currentSession = demoSession();
  try { const session=await currentSession; response = await fetch(`${API}${path}`, { cache:'no-store', method: body === undefined ? 'GET' : 'POST', headers: { 'Content-Type': 'application/json', ...(session ? { 'X-BrownIn-Session': session } : {}), ...(token ? { 'Idempotency-Key': token } : {}) }, body: body === undefined ? undefined : JSON.stringify(body), signal: AbortSignal.timeout(60000) }); }
  catch { if (sessionExpired) throw new Error(expiredSessionMessage); throw new Error('The simulation server is taking longer than expected. Try again shortly.'); }
  if (response.status === 410) {
    if (sessionPromise === currentSession) {
      sessionExpired = true;
      try { sessionStorage.removeItem('brownin-demo-session'); } catch { /* Storage optional. */ }
    }
    throw new Error(expiredSessionMessage);
  }
  const result = await response.json();
  if (!response.ok) {
    const detail = result.detail;
    const error = new Error(typeof detail === 'string' ? detail : detail?.code || `Request rejected (${response.status})`);
    Object.assign(error, { status: response.status, code: detail?.code }); throw error;
  }
  return result;
}

const entries = ['landing', 'console', 'tour', 'review', 'failure', 'audit', 'division', 'concepts'] as const;
type Entry = typeof entries[number];

function consoleEntry(entry: Entry) {
  return entry === 'console' || entry === 'tour' || entry === 'audit' ? entry : undefined;
}

function currentEntry(): Entry {
  const entry = new URLSearchParams(window.location.search).get('view');
  return entries.find(value => value === entry) ?? 'landing';
}

async function readConsole(feederId: string) {
  const [feeders, homes, receipts, credits, faults, evidence, health, history] = await Promise.all([
    api('/feeders'), api(`/homes?feeder_id=${feederId}`), api('/receipts'), api('/credits'), api('/faults'), api('/evidence'), api('/healthz'),
    api(`/events?feeder_id=${feederId}`).catch(() => undefined),
  ]);
  const feeder = feeders.feeders.find((f: Data) => f.id === feederId);
  const eventId = feeder?.event_id;
  const [state, proposal, safety] = eventId ? await Promise.all([api(`/events/${eventId}/state`), api(`/events/${eventId}/proposal`), api(`/events/${eventId}/safety-case`)]) : [null, null, null];
  return { feeders: feeders.feeders, feeder, homes: homes.homes, receipts: receipts.receipts,
    credits, faults: faults.tickets, evidence, health, publicReadOnly: health.public_read_only,
    isolatedDemo: health.isolated_demo && !health.public_read_only, eventId, state, proposal, safety, history };
}

type Snapshot = Awaited<ReturnType<typeof readConsole>>;

export default function App() {
  const [entry, setEntry] = useState(currentEntry);
  const [workspace, setWorkspace] = useState(() => consoleEntry(entry));
  useEffect(() => {
    const restore = () => {
      const next = currentEntry();
      if (next !== 'division' && next !== 'concepts' && !consoleEntry(next)) setInitialSnapshot(undefined);
      if (next !== 'division' && next !== 'concepts') setWorkspace(consoleEntry(next));
      pending.current = undefined;
      setOpening('');
      setEntry(next);
    };
    window.addEventListener('popstate', restore);
    return () => window.removeEventListener('popstate', restore);
  }, []);
  useEffect(() => { window.scrollTo(0, 0); }, [entry]);

  const pending = useRef<symbol>();
  const [initialSnapshot, setInitialSnapshot] = useState<Snapshot>();
  const [opening, setOpening] = useState('');
  async function openWorkspace(next: 'console' | 'tour' | 'audit') {
    if (pending.current) return;
    const attempt = Symbol();
    pending.current = attempt;
    setOpening('Preparing your simulation… The first visit can take a minute.');
    try {
      const snapshot = await readConsole('F-12').catch(error => {
        if (!sessionExpired || pending.current !== attempt) throw error;
        clearDemoSession();
        restoredDemo = true;
        return readConsole('F-12');
      });
      if (pending.current === attempt) {
        setInitialSnapshot(snapshot);
        navigate(next);
      }
    } catch {
      if (pending.current === attempt) {
        if (sessionExpired) clearDemoSession();
        setOpening('The simulation is still starting. Select the button again to retry.');
      }
    } finally {
      if (pending.current === attempt) pending.current = undefined;
    }
  }

  function navigate(next: Entry) {
    pending.current = undefined;
    setOpening('');
    if (next === entry) return;
    if (next === 'landing' || next === 'review' || next === 'failure') setInitialSnapshot(undefined);
    const url = new URL(window.location.href);
    url.hash = '';
    if (next === 'landing') url.searchParams.delete('view');
    else url.searchParams.set('view', next);
    window.history.pushState(null, '', url);
    if (next !== 'division' && next !== 'concepts') setWorkspace(consoleEntry(next));
    setEntry(next);
  }

  const home = () => navigate('landing');
  const openConsole = () => navigate('console');
  const startTour = () => openWorkspace('tour');
  const startReview = () => navigate('review');
  const startFailure = () => navigate('failure');
  const openDivision = () => navigate('division');
  const openAudit = () => navigate('audit');
  const openConcepts = () => navigate('concepts');
  const status = opening && <div className="startup-notice" role="status">{opening}</div>;
  if (entry === 'concepts' && !workspace) return <Concepts home={home} openConsole={openConsole} />;
  if (entry === 'failure') return <FailureWalkthrough apiBase={API} finish={home} />;
  if (entry === 'division' && !workspace) return <>{status}<Suspense fallback={<p role="status">Loading division business case…</p>}>
    <DivisionScreen apiBase={API} home={home} openAudit={openAudit} openConsole={openConsole} />
  </Suspense></>;
  if (entry === 'review') return <>{status}<ReviewerTour apiBase={API} finish={home} fullTour={startTour} openConsole={openConsole} openDivision={openDivision} /></>;
  if (entry === 'landing') return <>{status}<Landing startFailure={startFailure} startReview={startReview} openConsole={openConsole} startTour={startTour} openEvidence={openAudit} openDivision={openDivision} openConcepts={openConcepts} /></>;
  const divisionOpen = entry === 'division';
  return <Console initialSnapshot={initialSnapshot} key={workspace} startGuide={workspace === 'tour'}
    initialView={workspace === 'audit' ? 'Audit & Limits' : 'Operations'}
    onHome={home} onReview={startReview} onFailure={startFailure} onDivision={openDivision}
    divisionOpen={divisionOpen} conceptsOpen={entry === 'concepts'} onConcepts={openConcepts} closeDivision={() => navigate(workspace ?? 'console')} />;
}

function Console({ initialSnapshot, startGuide, initialView, onHome, onReview, onFailure, onDivision, divisionOpen, conceptsOpen, onConcepts, closeDivision }: { initialSnapshot?: Snapshot; startGuide: boolean; initialView: View; onHome: () => void; onReview: () => void; onFailure: () => void; onDivision: () => void; divisionOpen: boolean; conceptsOpen: boolean; onConcepts: () => void; closeDivision: () => void }) {
  const referenceOpen = divisionOpen || conceptsOpen;
  const [view, setView] = useState<View>(initialView);
  const consoleMain = useRef<HTMLElement>(null);
  const previouslyInDivision = useRef(false);
  useEffect(() => {
    if (!referenceOpen && previouslyInDivision.current) consoleMain.current?.focus();
    previouslyInDivision.current = referenceOpen;
  }, [referenceOpen]);
  const currentView = useRef(view);
  currentView.current = view;
  const [tour, setTour] = useState<number | null>(null);
  const [rotationRun, setRotationRun] = useState(0);
  const currentTour = useRef(tour);
  currentTour.current = tour;
  const [menuOpen, setMenuOpen] = useState(false);
  const [sectionsOpen, setSectionsOpen] = useState(true);
  const [walkthroughsOpen, setWalkthroughsOpen] = useState(false);
  const [activeSection, setActiveSection] = useState<string | null>(null);
  const [sectionJump, setSectionJump] = useState<string | null>(null);
  useLayoutEffect(() => {
    if (!sectionJump) return;
    const target = document.getElementById(sectionJump);
    if (target instanceof HTMLDetailsElement) target.open = true;
    target?.focus({ preventScroll: true });
    target?.scrollIntoView({ block: 'start' });
    setSectionJump(null);
  }, [sectionJump]);
  const [error, setError] = useState('');
  const expired = error === expiredSessionMessage;
  function go(next: number) {
    if (!stops[next]) { setTour(null); return; }
    if (stops[next][1] === '[data-tour="rotating-dispatch"]') setRotationRun(run => run + 1);
    setMenuOpen(false);
    setSectionsOpen(true);
    setActiveSection(null);
    if (stops[next][0] !== 'Audit & Limits') setAuditEvent(null);
    setView(stops[next][0]);
    setTour(next);
  }
  function advance(selector: string) {
    if (currentTour.current !== null && stops[currentTour.current][1] === selector) go(currentTour.current + 1);
  }
  const [selected, setSelected] = useState('F-12');
  const [transformers, setTransformers] = useState<Data[]>([]);
  const [transformer, setTransformer] = useState('');
  useEffect(() => {
    let current=true; setTransformers([]); setTransformer('');
    api(`/feeders/${selected}/network`).then(result => { if (current) { setTransformers(result.transformers); setTransformer(result.transformer_id); } })
      .catch(() => { if (current) setTransformers([]); });
    return () => { current=false; };
  }, [selected]);
  const [data, setData] = useState<Data | null>(initialSnapshot ?? null);
  const guidedStarted = useRef(false);
  useEffect(() => { if (startGuide && data && !guidedStarted.current) { guidedStarted.current = true; go(0); } }, [data, startGuide]);
  const [connected, setConnected] = useState<boolean | null>(initialSnapshot ? true : null);
  const [notice, setNotice] = useState<{ view: View; text: string } | null>(null);
  useEffect(() => {
    if (!notice) return;
    if (notice.view !== view) {
      setNotice(null);
      return;
    }
    const timer = window.setTimeout(() => setNotice(null), 6000);
    return () => window.clearTimeout(timer);
  }, [notice, view]);
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(!initialSnapshot);
  const [filter, setFilter] = useState('');
  const [search, setSearch] = useState('');
  const [homeId, setHomeId] = useState('');
  const [jobId, setJobId] = useState<number | null>(null);
  const [relayId, setRelayId] = useState('');
  const [relayError, setRelayError] = useState('');
  const [participation, setParticipation] = useState<{ homeId: string; eventId?: string; info?: Participation; failed?: boolean }>();
  const [commissionDrafts, setCommissionDrafts] = useState<Record<string, Record<string, boolean>>>({});
  const [hindi, setHindi] = useState(false);
  const [verification, setVerification] = useState<Data | null>(null);
  const [auditEvent, setAuditEvent] = useState<{ event: HistoryEvent; safety?: Data; error?: boolean } | null>(null);
  const request = useRef(0);
  const preparedFeeder = useRef(initialSnapshot?.feeder.id);
  const mounted = useRef(true);
  const lock = useRef(false);
  const currentFeeder = useRef(selected);
  currentFeeder.current = selected;
  async function load(feederId = selected, recovering = false) {
    const version = ++request.current;
    try {
      const {health, ...records} = await readConsole(feederId);
      if (version !== request.current || !mounted.current) return;
      setData(records); setConnected(true); setError('');
      if (restoredDemo && health.isolated_demo && !health.public_read_only) {
        restoredDemo = false;
        setNotice({ view: currentView.current, text: 'Your previous demo is no longer available. A fresh private simulation is ready.' });
      }
    } catch (e) {
      if (version !== request.current || !mounted.current) return;
      if ((e as Error).message === expiredSessionMessage && !recovering) {
        clearDemoSession();
        restoredDemo = true;
        setData(null);
        setProof(null);
        setVerification(null);
        setAuditEvent(null);
        setHomeId('');
        setJobId(null);
        setParticipation(undefined);
        setCommissionDrafts({});
        pendingKeys.current.clear();
        if (currentTour.current !== null) go(0);
        setLoading(true);
        await load(feederId, true);
        return;
      }
      setConnected(false);
      setError((e as Error).message);
    }
    finally { if (version === request.current && mounted.current) setLoading(false); }
  }
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; request.current++; }; }, []);
  useEffect(() => {
    if (!menuOpen) return;
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === 'Escape' && tour === null) setMenuOpen(false);
    };
    window.addEventListener('keydown', closeOnEscape);
    return () => window.removeEventListener('keydown', closeOnEscape);
  }, [menuOpen, tour]);
  useEffect(() => {
    const prepared = preparedFeeder.current === selected;
    if (!prepared) preparedFeeder.current = undefined;
    if (!prepared) { setData(null); setLoading(true); setHomeId(''); setJobId(null); setRelayId(''); setRelayError(''); setNotice(null); setVerification(null); setAuditEvent(null); }
    let cancelled = false;
    let timer: number;
    async function refresh() {
      if (!lock.current && document.visibilityState === 'visible') await load(selected);
      if (!cancelled) timer = window.setTimeout(refresh, 5000);
    }
    const resume = () => {
      if (document.visibilityState === 'visible' && !lock.current) void load(selected);
    };
    document.addEventListener('visibilitychange', resume);
    if (prepared) timer = window.setTimeout(refresh, 5000);
    else void refresh();
    return () => {
      document.removeEventListener('visibilitychange', resume);
      cancelled = true;
      window.clearTimeout(timer);
      request.current++;
    };
  }, [selected]);
  async function act(work: () => Promise<any>, success: string) {
    if (lock.current) return;
    lock.current = true; setBusy(true); setError(''); setNotice(null);
    const feederId = selected;
    try {
      await work();
      if (currentFeeder.current === feederId) {
        const before = sessionPromise;
        setNotice({ view, text: success });
        await load(feederId);
        return before === sessionPromise;
      }
    } catch (e) {
      if (currentFeeder.current === feederId) {
        const before = sessionPromise;
        await load(feederId);
        if (before === sessionPromise) setError((e as Error).message);
      }
    }
    finally { lock.current = false; if (mounted.current) setBusy(false); }
  }
  const pendingKeys = useRef(new Map<string, string>());
  const [proof, setProof] = useState<Data | null>(null);
  async function command(path: string) {
    const key = pendingKeys.current.get(path) ?? crypto.randomUUID();
    pendingKeys.current.set(path, key);
    const result = await api(path, {}, key);
    pendingKeys.current.delete(path);
    return result;
  }
  const f = data?.feeder;
  const state = data?.state;
  const proposal = data?.proposal;
  const eventId = data?.eventId;
  useEffect(() => {
    if (view !== 'Households' || !homeId || !data || !connected) return;
    let current = true;
    api(`/homes/${homeId}/participation`).then(info => {
      if (current && info.event_id === (eventId ?? null)) setParticipation({ homeId, eventId, info });
    }).catch(() => { if (current) setParticipation({ homeId, eventId, failed: true }); });
    return () => { current = false; };
  }, [view, homeId, data, connected, eventId]);
  const auditId = auditEvent?.event.event_id ?? eventId;
  const auditSafety = auditEvent ? auditEvent.safety : data?.safety;
  const auditReplay = auditEvent ? auditEvent.event.replay_available : ['closed', 'aborted'].includes(state?.status);
  const [auditFromJob, setAuditFromJob] = useState(false);
  async function openEventAudit(event: HistoryEvent, destination: 'proof' | 'safety-case', fromJob = false) {
    setAuditFromJob(fromJob);
    setAuditEvent({ event });
    if (fromJob && currentTour.current !== null && stops[currentTour.current][1] === '[data-tour="commission"]') {
      setTour(currentTour.current + 1);
    } else {
      setTour(null);
    }
    setView('Audit & Limits');
    setActiveSection(destination);
    if (currentTour.current === null || !fromJob) setSectionJump(fromJob ? 'repair-audit' : destination);
    try {
      const safety = await api(`/events/${event.event_id}/safety-case`);
      setAuditEvent(current => current?.event === event ? { event, safety } : current);
    } catch {
      setAuditEvent(current => current?.event === event ? { event, error: true } : current);
    }
  }
  const home = data?.homes.find((h: Data) => h.id === homeId);
  const eventAction = (action: string) => act(() => command(`/events/${eventId}/${action}`), `${action === 'step' ? 'Advanced the simulation' : `Event ${action} completed`}. [SIM]`).then(ok => { if (ok) advance(`[data-tour="${action}"]`); });
  const fault = (type: string, count: number) => act(async () => {
    try { await api(`/events/${eventId}/inject-fault`, { type, count, home_id: null }); }
    catch (e) { if (type !== 'medical_override' || (e as Data).status !== 403 || (e as Data).code !== 'MEDICAL_PROTECTED_IMMUTABLE') throw e; }
  }, type === 'medical_override' ? 'HTTP 403: MEDICAL_PROTECTED_IMMUTABLE. Rejected attempt recorded in audit.' : ['missing_soc', 'consent_loss', 'medical_change', 'invalid_capacity'].includes(type) ? 'Fault recorded. Step or close the event to run the safety check. [SIM]' : 'Fault injected; relay state and repair queue updated. [SIM]');
  const [scenario, setScenario] = useState('sunny');
  const [targetPhase, setTargetPhase] = useState('');
  const [equipmentGuard, setEquipmentGuard] = useState(false);
  const [profileModel, setProfileModel] = useState(false);
  const [ageFactor, setAgeFactor] = useState('1');
  const [temperatureFactor, setTemperatureFactor] = useState('1');
  const validCapacityFactors = [ageFactor, temperatureFactor].every(value => value.trim() !== '' && Number.isFinite(Number(value)) && Number(value) >= 0.01 && Number(value) <= 1);
  const [phaseShortage, setPhaseShortage] = useState('0.5');
  const [eventCap, setEventCap] = useState('');
  const [waveCap, setWaveCap] = useState('');
  const validWaveCap = waveCap.trim() === '' || (Number.isFinite(Number(waveCap)) && Number(waveCap) > 0 && Number(waveCap) <= 10000);
  const validEventCap = eventCap.trim() === '' || (Number.isFinite(Number(eventCap)) && Number(eventCap) > 0 && Number(eventCap) <= 10000);
  const create = () => act(async () => { const e = await api('/events', { feeder_id: selected, solar_scenario: scenario || null, target_phase: targetPhase || null, equipment_guard: equipmentGuard, profile_model: profileModel, ...(eventCap.trim() ? {max_active_kw:Number(eventCap)} : {}), ...(waveCap.trim() ? {max_wave_kw:Number(waveCap)} : {}), ...(profileModel ? {age_capacity_factor: Number(ageFactor), temperature_capacity_factor: Number(temperatureFactor)} : {}), ...(targetPhase ? {forecast_deficit_kw: Number(phaseShortage), target_transformer_id:transformer} : {}) }); await api(`/events/${e.event_id}/proposal`); }, 'Proposal ready. Check whether approval is available. [SIM]').then(ok => { if (ok) advance('[data-tour="create"]'); });
  const active = state && ['running', 'approved'].includes(state.status);
  const tourTarget = tour === null ? '' : stops[tour][1];
  const finished = ['closed', 'aborted'].includes(state?.status);
  function walkthroughHint() {
    if (error) return error;
    if ((tourTarget === '#household-toolbar' || tourTarget === '#household-preview') && !active) {
      return 'Approve and run an event before trying a mid-event opt-out.';
    }
    if (tourTarget === '#repair-audit' && !auditFromJob) {
      return 'Go back and open the event audit from a repair job to see its records.';
    }
    const eventControls = ['create', 'approve', 'step', 'gateway-loss', 'close', 'apply-charge'];
    const target = tourTarget.match(/^\[data-tour="([^"]+)"\]$/)?.[1];
    if (data?.publicReadOnly && target && eventControls.includes(target)) {
      return 'This sample is read-only. Continue the guide or start an interactive demo from the overview.';
    }
    switch (target) {
      case 'create':
        return active ? 'An event is already active. Continue to see its controls.' : undefined;
      case 'approve':
        if (proposal?.recommended_action === 'refuse_unsafe') return 'The plan was refused because it could not safely cover the request. Try the Quick walkthrough to see a smaller request succeed.';
        return state?.status !== 'proposed' ? 'A pending proposal is needed to approve. You can continue exploring.' : undefined;
      case 'gateway-loss':
        return !active || !state?.active_homes ? 'The gateway test needs an active event with homes on battery. Continue if you skipped dispatch.' : undefined;
      case 'step':
      case 'close':
        return !active ? 'Approve an event first, or continue exploring.' : undefined;
      case 'alternatives':
      case 'utility-response':
        if (!state?.delivery?.interval_kw?.length) return 'Run a 15-minute interval to populate the comparison. You can continue exploring.';
        return target === 'alternatives' && state.target_phase ? 'This appliance-delay comparison is available for feeder-wide events.' : undefined;
      case 'apply-charge':
      case 'outage-result':
      case 'solar-lab':
      case 'second-shortage':
        if (!state?.rebound?.policies) return 'Close a supported event to see these recovery tools. You can continue exploring.';
        if (target === 'outage-result' && !state.applied_recovery) return 'Apply recharge to populate the household comparison.';
        return target === 'apply-charge' && state.applied_recovery?.slots === 16 ? 'Recovery is complete. Continue to the household comparison.' : undefined;
      case 'recovery':
      case 'replay':
      case 'business-case':
        return !finished ? 'Finish an event to see its results, or continue exploring.' : undefined;
      case 'faults':
        return !data?.faults.some((ticket: Data) => ticket.feeder_id === selected) ? 'No repair ticket was recorded. The queue stays empty if you skipped the gateway test.' : undefined;
      default:
        return undefined;
    }
  }
  const currentEvent: HistoryEvent | undefined = data?.history?.events.find((event: HistoryEvent) => event.event_id === eventId);
  const previewStart = f?.simulated_time ? Date.parse(f.simulated_time) : null;
  const day = 86400000;
  const nextStart = previewStart === null ? null : previewStart + (scenario ? (16200000 - previewStart % day + day) % day : 0);
  const requestStart = currentEvent?.start ?? (nextStart === null ? null : new Date(nextStart).toISOString());
  const requestEnd = currentEvent?.request_end ?? (requestStart ? new Date(Date.parse(requestStart) + (data?.history?.request_minutes ?? 60) * 60000).toISOString() : null);
  const planRequest = state?.deficit_kw ?? f?.deficit_kw ?? 0;
  const refused = state?.status === 'proposed' && proposal?.recommended_action === 'refuse_unsafe';
  const forecast = f?.forecast?.map((point: Data, index: number) => ({
    ...point, timestamp: requestStart ? new Date(Date.parse(requestStart) + index * 900000).toISOString() : point.timestamp,
  })) ?? [];
  const visibleHomes = data?.homes.filter((h: Data) => (!filter || h.exclusion_reason === filter) && h.id.toLowerCase().includes(search.toLowerCase())) || [];
  const peakRelief = Math.max(0, ...(state?.series || []).map((point: Data) => state?.target_phase ? point.phase_estimate?.estimated_kw?.[state.target_phase] || 0 : point.confirmed_relief_kw || 0));
  const pageSections: Record<View, [string, string, boolean][]> = {
    Operations: [
      ['feeder-overview', 'Feeder overview', true], ['event-controls', 'Tonight’s plan', true], ['recent-events', 'Recent events', true],
      ['rotating-dispatch', 'Rotating dispatch', true],
      ['delivery', 'Event delivery', true], ['command-evidence', 'Device evidence', !!state?.command_summary],
      ['utility-response', 'Utility response', !!state?.delivery?.interval_kw?.length],
      ['alternatives', 'Appliance delay', !!state?.delivery && !state.target_phase],
      ['event-summary', 'Event summary', finished], ['forecast', 'Load and supply', true],
      ['recharge', 'Recharge strategies', !!state?.rebound], ['solar-lab', 'Solar-aware recharge', !!state?.rebound?.policies],
      ['second-shortage', 'Second shortage', !!state?.rebound?.policies], ['home-backup', 'Household backup', !!state?.rebound?.policies],
      ['network-details', 'Network and phases', true], ['fault-injection', 'Simulate a fault', true],
      ['envelope-exclusions', 'Excluded homes', !!proposal],
    ],
    Households: [
      ['household-list', 'Household list', true], ['household-preview', 'Household preview', true],
      ['equipment-scenario', 'Equipment and reserve', true], ['battery-lab', 'Battery profiles', true],
    ],
    'Field Work': [['faults', 'Job queue', true], ['commission', 'Commissioning', true]],
    'Audit & Limits': [
      ['proof', 'Event replay', true], ['safety-case', 'Safety case', true], ['business-case', 'Legacy dispatch economics', finished],
      ['service-evidence', 'Recovery and service limits', true],
      ['scenario-matrix', 'Scenario matrix', true], ['two-event', 'Two-shortage comparison', true],
      ['matched-evidence', 'Monthly comparisons', true], ['fairness', 'Fairness', true],
      ['receipts', 'Receipts', true], ['scorecard', 'Readiness scorecard', true], ['pilot-path', 'Pilot requirements', true],
      ['limits', 'Simulation limits', true],
    ],
  };
  const draftChecks = commissionDrafts[homeId] ?? {};
  const changedChecks = Object.fromEntries(Object.entries(draftChecks).filter(([item, checked]) => checked !== !!home?.commissioning?.[item]));
  const jobs: Data[] = data?.faults.filter((ticket: Data) => ticket.feeder_id === selected) ?? [];
  const job = jobs.find(ticket => ticket.id === jobId && ticket.home_id === homeId);
  function openJob(ticket: Data) {
    setHomeId(ticket.home_id);
    setJobId(ticket.id);
    setActiveSection('commission');
    if (currentTour.current !== null && stops[currentTour.current][1] === '[data-tour="faults"]') {
      advance('[data-tour="faults"]');
    } else {
      setSectionJump('commission');
    }
  }
  function inspectJobAudit(ticket: Data) {
    const id = `E-${String(ticket.event_id).padStart(3, '0')}`;
    const event = data?.history?.events.find((row: HistoryEvent) => row.event_id === id);
    void openEventAudit(event ?? {
      event_id: id, feeder_id: selected, start: ticket.start, request_end: null,
      target_phase: null, transformer_id: null, requested_kw: 0, delivered_kwh: null,
      participating_homes: 0, outcome: 'Gateway fault', replay_available: false,
    }, 'safety-case', true);
  }
  const homeStatus = participation && participation.homeId === homeId && participation.eventId === eventId ? participation : undefined;
  const transformerPicker = <label>Transformer for phase scenario<select value={transformer} disabled={busy || active || !transformers.length} onChange={e => setTransformer(e.target.value)}>{transformers.length ? transformers.map(item => <option key={item.id} value={item.id}>{item.label} · {item.id}</option>) : <option value="">Network unavailable</option>}</select></label>;
  return <div className="app-shell">
    <a className="skip-link" href="#main">Skip to content</a>
    <aside className={`sidebar${menuOpen ? ' menu-open' : ''}`}>
      <div className="sidebar-heading">
        <button className="sidebar-brand" onClick={onHome} aria-label="BrownIn overview"><BrownInBrand /></button>
        <button className="mobile-menu-toggle" onClick={() => setMenuOpen(!menuOpen)} aria-label={menuOpen ? 'Close navigation' : 'Open navigation'}
          aria-expanded={menuOpen} aria-controls="main-navigation"><Icon name={menuOpen ? 'close' : 'menu'} /></button>
      </div>
      <nav id="main-navigation" aria-label="Main navigation">
        <div className="sidebar-workspace">
          {views.map(v => {
            const selectedView = !referenceOpen && view === v;
            const expanded = selectedView && sectionsOpen;
            return <div className="nav-branch" key={v}>
              <div className="nav-page-row" data-current={selectedView}>
                <button data-view={v} aria-label={v} aria-current={selectedView ? 'page' : undefined} onClick={() => {
                  setMenuOpen(false);
                  if (referenceOpen) {
                    closeDivision();
                    if (view === v) return;
                  }
                  if (tour !== null && tourTarget === `[data-view="${v}"]`) go(tour + 1);
                  else {
                    setAuditEvent(null);
                    setView(v);
                    setSectionsOpen(true);
                    setActiveSection(null);
                    setTour(null);
                    window.scrollTo(0, 0);
                  }
                }}><Icon name={viewIcons[v]} /><span>{v}</span></button>
                {selectedView && <button className="branch-toggle" aria-label={`${expanded ? 'Hide' : 'Show'} ${v} sections`}
                  aria-controls="page-sections" aria-expanded={expanded} onClick={() => setSectionsOpen(!expanded)}><Icon name="chevron" /></button>}
              </div>
              {selectedView && <ul id="page-sections" className="sidebar-branches" hidden={!expanded}>
                {data && pageSections[v].filter(([, , available]) => available).map(([id, label]) => <li key={id}>
                  <button aria-current={activeSection === id ? 'location' : undefined} onClick={() => {
                    setTour(null);
                    setMenuOpen(false);
                    setActiveSection(id);
                    setSectionJump(id);
                  }}>{label}</button>
                </li>)}
              </ul>}
            </div>;
          })}
          <div className="nav-page-row" data-current={divisionOpen}>
            <button aria-current={divisionOpen ? 'page' : undefined} onClick={() => { setMenuOpen(false); onDivision(); }}>
              <Icon name="business" /><span>Division business case</span>
            </button>
          </div>
          <div className="nav-page-row" data-current={conceptsOpen}>
            <button aria-current={conceptsOpen ? 'page' : undefined} onClick={() => { setMenuOpen(false); onConcepts(); }}>
              <Icon name="guide" /><span>Help &amp; Concepts</span>
            </button>
          </div>
        </div>
        <div className="sidebar-guides">
          <button className="sidebar-walkthrough nav-disclosure" aria-expanded={walkthroughsOpen} aria-controls="walkthrough-links"
            onClick={() => setWalkthroughsOpen(!walkthroughsOpen)}><Icon name="guide" /><span>Walkthroughs</span><Icon name="chevron" className="disclosure-icon" /></button>
          <ul id="walkthrough-links" className="sidebar-branches" hidden={!walkthroughsOpen}>
            <li><button disabled={!data || busy} onClick={() => { setMenuOpen(false); setWalkthroughsOpen(false); if (referenceOpen) closeDivision(); go(0); }}>Full walkthrough</button></li>
            <li><button onClick={onReview}>Quick walkthrough</button></li>
            <li><button onClick={onFailure}>Failure walkthrough</button></li>
          </ul>
          <button className="sidebar-home" onClick={onHome}><Icon name="left" />Project overview</button>
        </div>
      </nav>
      <p className="operator"><span className="workspace-indicator" aria-hidden="true" /> Simulation workspace<br />Synthetic data · Emulated devices</p>
    </aside>
    {divisionOpen && <Suspense fallback={<p className="workspace" role="status">Loading division business case…</p>}>
      <DivisionScreen apiBase={API} home={onHome} openAudit={() => {
        setAuditEvent(null); setView('Audit & Limits'); setTour(null); setActiveSection(null); closeDivision();
      }} embedded />
    </Suspense>}
    {conceptsOpen && <Concepts home={onHome} embedded />}
    <main className="workspace" id="main" ref={consoleMain} tabIndex={-1} hidden={referenceOpen}><header className="page-header"><div><p className="workspace-path">Simulation workspace <span aria-hidden="true">/</span> {view}</p><h1>{view}</h1></div><div className="header-controls">{f?.simulated_time && <span className="sim-clock">Simulated time<br /><b>{formatIST(f.simulated_time)}</b></span>}<label>Feeder<select aria-label="Feeder" value={selected} disabled={busy} onChange={e => setSelected(e.target.value)}>{data?.feeders?.length ? data.feeders.map((x: Data) => <option key={x.id}>{x.id}</option>) : <option>{selected}</option>}</select></label><span className={`live${connected === false ? ' offline' : ''}`}>{loading || connected === null ? 'Connecting…' : connected ? 'API connected' : 'Connection issue'}</span></div></header>
      {data?.publicReadOnly && <div className="message" role="status"><b>Public read-only sample.</b> Event controls and saved changes are disabled for all visitors. Run BrownIn locally for the interactive walkthrough. Charts and read-only comparisons use simulated data.</div>}
      {data?.isolatedDemo && !expired && <div className="session-strip"><span><strong>Private demo</strong> · Expires after one hour of inactivity</span><button className="product-link" onClick={restartDemo}>Start a fresh demo</button></div>}
      {error && <div className="message error" role="alert">{error} {expired ? <button disabled={loading || busy} onClick={() => { clearDemoSession(); setLoading(true); void load(); }}>Start a fresh demo</button> : <button disabled={busy} onClick={() => void load()}>Retry connection</button>}</div>}
      {notice?.view === view && <div className="message confirmation" role="status">
        <Icon name="check" />{notice.text}
        <button aria-label="Dismiss confirmation" onClick={() => setNotice(null)}><Icon name="close" /></button>
      </div>}
      {!data && <section className="panel block">
        <h2>{loading ? 'API warming up' : 'Controller unavailable'}</h2>
        <p role="status">You can review the saved simulation while the API connects. Event controls will appear when the console is ready.</p>
        <button onClick={onDivision}>Open saved Division benchmark <Icon name="right" /></button>
        {view === 'Audit & Limits' && <details><summary>Saved recovery and service limits</summary><ServiceEvidence /></details>}
      </section>}
      {data && <>
        {view === 'Operations' && <>
          <section id="feeder-overview" tabIndex={-1} className="summary-cards ops-metrics" aria-label="Selected feeder metrics"><Metric label="Reduction needed" value={`${number(state?.deficit_kw ?? f.deficit_kw)} kW`} detail={state?.target_phase ? `Phase ${state.target_phase} shortage` : "Forecast shortage on the shared line"} /><Metric label="Safely available" value={`${number((state?.target_phase || state?.equipment_guard) ? proposal?.safely_eligible_kw : f.available_kw)} kW`} detail="Estimated from eligible homes" /><Metric label="Confirmed now" value={`${number(state?.target_phase ? state.target_relief_kw : state?.relief_kw ?? 0)} kW`} detail={state?.target_phase ? "Estimated on target phase from simulated switches" : "Simulated homes currently on battery"} /><Metric label="Peak confirmed" value={`${number(peakRelief)} kW`} detail={state?.target_phase ? "Highest estimated phase reduction, not measured" : "Highest recorded event snapshot, not a duration guarantee"} /></section>
          <div className="ops-grid">
            <section id="event-controls" tabIndex={-1} className="panel event-controls"><h2>Tonight’s plan</h2><p>{selected}{state?.target_phase ? ` · ${state.target_transformer_id} · Phase ${state.target_phase}` : ' · Feeder-wide'}{eventId && ` · ${eventId}`}<br />{requestWindow(requestStart, requestEnd)}</p><p className="event-status" data-status={state?.status}>{state?.status || 'No event yet'}</p>{proposal && <>{refused && <p className="unsafe">Approval blocked. The utility must cover the full {number(planRequest, 2)} kW request.</p>}<p className={proposal.recommended_action === 'refuse_unsafe' ? 'unsafe' : ''}><b>{proposal.recommended_action === 'refuse_unsafe' ? 'Proposal refuses unsafe dispatch' : 'Dispatch recommended in proposal'}</b></p><p>{number(proposal.recruited_homes, 0)} selected / {number(proposal.eligible_homes, 0)} eligible at proposal</p><p>{number(proposal.deficit_kw)} kW requested · {number(state?.target_phase ? state.target_relief_kw : state?.relief_kw ?? 0)} kW {state?.target_phase ? "estimated on phase" : "confirmed now"} · {number(proposal.expected_relief_kw)} kW proposed</p></>}
              <div className="event-setup">
              <label>Constraint for next event <select disabled={busy || active} value={targetPhase} onChange={e => setTargetPhase(e.target.value)}><option value="">Feeder shortage</option><option value="A">Transformer phase A</option><option value="B">Transformer phase B</option><option value="C">Transformer phase C</option></select></label>
              {targetPhase && transformerPicker}
              {targetPhase && <label>Assumed phase shortage (kW)<input type="number" min="0.01" max="10000" step="0.1" value={phaseShortage} onChange={e => setPhaseShortage(e.target.value)} disabled={busy || active} /></label>}
              <label>Scenario for next event <select disabled={busy || active} value={scenario} onChange={e => setScenario(e.target.value)}>
                <option value="sunny">10:00 IST shortage, sunny recovery</option><option value="cloudy">10:00 IST shortage, cloudy recovery</option><option value="">Continue at feeder clock</option>
              </select></label>
              </div>
              <details className="event-advanced">
                <summary>Advanced settings</summary>
                <div className="event-setup">
                  {!targetPhase && transformerPicker}
                  <label>Optional total active load cap (kW) <input type="number" min="0.01" max="10000" step="0.1" placeholder="No cap" value={eventCap} disabled={busy || active} onChange={e => setEventCap(e.target.value)} /></label><p>This assumed cap limits the combined backed load of homes on battery, including all phases. Leave blank for the original uncapped simulation. It is not a verified network operating limit.</p>
                  <label>Optional load cap per recruitment wave (kW)<input type="number" min="0.01" max="10000" step="0.1" placeholder="No cap" value={waveCap} disabled={busy || active} onChange={e => setWaveCap(e.target.value)} /></label><p>Limits the total backed load added in each simulated recruitment wave. The initial wave must cover the request within all selected caps. This is not a physical ramp-rate limit.</p>
                  <label className="equipment-guard-toggle"><input type="checkbox" checked={equipmentGuard} disabled={busy || active} onChange={e => { setEquipmentGuard(e.target.checked); if (!e.target.checked) setProfileModel(false); }} />Apply saved equipment checks [SIM]</label>
                  {equipmentGuard && <label className="equipment-guard-toggle"><input type="checkbox" checked={profileModel} disabled={busy || active} onChange={e => setProfileModel(e.target.checked)} />Use illustrative battery profiles [SIM]</label>}
                  {profileModel && <div className="capacity-assumptions"><label>Assumed age capacity factor<input type="number" min="0.01" max="1" step="0.05" value={ageFactor} disabled={busy || active} onChange={e => setAgeFactor(e.target.value)} /></label><label>Assumed temperature capacity factor<input type="number" min="0.01" max="1" step="0.05" value={temperatureFactor} disabled={busy || active} onChange={e => setTemperatureFactor(e.target.value)} /></label><p>Values from 0.01 to 1 apply to every selected profile. For example, 0.8 and 0.9 use 72% of stored capacity. These are scenario assumptions, not measured health or temperature.</p></div>}
                  {equipmentGuard && <p>Homes need a saved compatible inverter, known battery type and reserve preference. Assumptions are frozen when the event is created. {profileModel ? 'Discharge, recharge and power limits use illustrative profiles and each home’s stored modelled capacity adjusted by the event factors. Battery comparison settings do not change the event.' : 'The event uses common battery efficiencies.'} No device has been validated.</p>}
                </div>
              </details>
              {targetPhase && <p>This user-set synthetic shortage targets {transformer}, phase {targetPhase}. Phase recharge uses assumed charger connections.</p>}
              {(state?.max_active_kw != null || state?.max_wave_kw != null) && <p>[SIM] Current limits: {state.max_active_kw == null ? 'no total active-load cap' : `${number(state.max_active_kw)} kW total active load`}; {state.max_wave_kw == null ? 'no per-wave cap' : `${number(state.max_wave_kw)} kW added per wave`}. {proposal?.cap_allows_request === false ? 'The initial selection cannot meet the requested reduction within these limits.' : 'The initial selection fits within these limits.'}</p>}
              {state?.solar_scenario && <p>Current event started at 10:00 IST. Assumed grid surplus: {state.solar_scenario === 'sunny' ? '12:00 to 14:00 IST' : 'none on this cloudy day'}.</p>}
              {active && <p>The final 15-minute delivery step can also run the staged reconnection, advancing the simulated clock further.</p>}
              <div className="actions"><button data-tour="create" className={!active && state?.status !== 'proposed' ? 'primary' : ''} disabled={busy || !connected || data?.publicReadOnly || active || !validEventCap || !validWaveCap || (profileModel && !validCapacityFactors) || (!!targetPhase && (!transformer || !Number.isFinite(Number(phaseShortage)) || Number(phaseShortage) <= 0 || Number(phaseShortage) > 10000))} onClick={create}>Create / Propose Event</button><button data-tour="approve" className={state?.status === 'proposed' && proposal?.recommended_action === 'dispatch' ? 'primary' : ''} disabled={busy || !connected || data?.publicReadOnly || !proposal || state?.status !== 'proposed' || proposal.recommended_action !== 'dispatch'} onClick={() => eventAction('approve')}>Approve Event</button><button data-tour="step" className={active ? 'primary' : ''} disabled={busy || !connected || data?.publicReadOnly || !active} onClick={() => eventAction('step')}>Step +15 min</button><button data-tour="close" disabled={busy || !connected || data?.publicReadOnly || !active} onClick={() => eventAction('close')}>Close Event</button><button className="danger" disabled={busy || !connected || data?.publicReadOnly || !state || !['proposed', 'approved', 'running'].includes(state.status)} onClick={() => eventAction('abort')}>Emergency Abort</button></div>
            </section>
            <section className="panel feeder-panel"><h2>Feeders</h2>{data.feeders.map((x: Data) => <button disabled={busy} className={`feeder ${x.id === selected ? 'selected' : ''}`} aria-pressed={x.id === selected} key={x.id} onClick={() => setSelected(x.id)}><span><b>{x.id}</b><small>{x.risk} risk · {number(x.deficit_kw)} kW shortfall</small></span><span className="feeder-event" data-status={x.event_status}>{x.event_status ? x.event_status.replaceAll('_', ' ') : 'No event'}</span></button>)}</section>
          </div>
          <EventHistory events={data.history?.events} open={openEventAudit} />
          {state?.equipment_guard && <p className="message">[SIM] This event uses saved equipment assumptions and each home's chosen reserve, with a minimum of 30%. {state.profile_model ? 'Illustrative battery-specific efficiencies and power limits apply.' : 'Common battery efficiencies apply.'} Editing the equipment scenario now does not change this event. Households can still skip.</p>}
          {state?.recovery_unavailable && <p className="message error" role="status">Recharge projection unavailable: a participating home’s backed load or battery capacity is unknown or invalid. [SIM]</p>}
          {state?.target_phase && <p className="message">[SIM] Transformer {state.target_transformer_id}, phase {state.target_phase} is the target. Phase power is estimated from simulated mappings. Household energy includes all backed phases. Recharge is a separate phase-aware projection. The feeder-only comparison is unavailable for this event.</p>}
          <details id="rotating-dispatch" tabIndex={-1} data-tour="rotating-dispatch" className="panel block">
            <summary>Rotating dispatch · Compare utility support [SIM]</summary>
            <RotatingDispatch key={rotationRun} request={api} />
          </details>
          <section id="delivery" tabIndex={-1} data-tour="delivery" className="panel block">
            <h2>Event delivery [SIM]</h2>
            <p>Each completed 15-minute interval counts toward the 60-minute request. Recharge is tracked separately.</p>
            {state?.battery_debt_kwh != null && <p>Battery energy used so far: {number(state.battery_debt_kwh, 2)} kWh, including discharge losses.</p>}
            {state?.delivery ? <div className="summary-cards">
              <Metric label="Fully covered" value={`${number(state.delivery.covered_minutes)} / 60 min`} detail="Time the homes supplied the entire requested reduction" />
              <Metric label="Energy shifted" value={`${number(state.delivery.shifted_kwh, 2)} kWh`} detail="Battery energy delivered to backed loads during the request" />
              <Metric label="Remaining shortfall" value={`${number(state.delivery.latest_shortfall_kw)} kW`} detail="Unmet reduction in the last completed interval" />
              <Metric label="Largest shortfall" value={`${number(state.delivery.largest_shortfall_kw)} kW`} detail="Largest unmet reduction across completed intervals" />
            </div> : <p>{state ? 'Interval delivery records are unavailable for this event.' : 'Create an event and advance one interval to see delivery.'}</p>}
          </section>
          {state?.command_summary && <section className="panel block" id="command-evidence" tabIndex={-1} data-tour="command-evidence"><h2>Command and device evidence [SIM]</h2>
            <p>These counts are emulated device records for this event. A reported relay state is not a measurement of electricity saved.</p>
            <div className="summary-cards"><Metric label="Commands sent" value={`${state.command_summary.commanded}`} detail="Simulated device commands across all waves" /><Metric label="Acknowledged" value={`${state.command_summary.acknowledged}`} detail="Devices that acknowledged a command" /><Metric label="Reported open now" value={`${state.command_summary.currently_reported_open}`} detail="Emulated relays currently reported open" /><Metric label="Measured reduction" value="Unavailable" detail="No feeder meter or independent measurement is connected" /></div>
            <p>{state.command_summary.ever_reported_open} devices reported open at least once; {state.command_summary.no_ack} commands received no acknowledgement. Released devices are not counted as currently open. The power figures above use simulated household loads.</p></section>}
          {state?.delivery?.interval_kw?.length > 0 && <UtilityResponse key={`utility-response-${eventId}`} eventId={eventId} phase={state.target_phase} intervalCount={state.delivery.interval_kw.length} />}
          {state?.delivery && !state.target_phase && <Alternatives delivery={state.delivery} target={state.deficit_kw} rebound={state.rebound} />}
          {!state?.target_phase && <section className="beneficiary"><h2>{number(active ? state.active_homes : proposal?.recruited_homes ?? 0, 0)} homes {active ? 'participating now' : 'proposed'} <Icon name="right" /> {number(active ? state.unbacked_neighbours_protected : proposal?.unbacked_neighbours_protected ?? 0, 0)} modelled non-enrolled homes</h2><p>[SIM] This is a household count. Backup ownership, income and avoided outages require separate evidence.</p></section>}
          {state && ['closed', 'aborted'].includes(state.status) && <section id="event-summary" tabIndex={-1} data-tour="summary" className="panel block"><h2>Event summary [SIM]</h2><p>{state.status === 'aborted' ? 'The event was stopped.' : 'The event has finished.'} The forecast {state.target_phase ? `phase ${state.target_phase}` : "feeder"} shortage was {number(state.deficit_kw)} kW. The highest recorded {state.target_phase ? "estimated phase reduction" : "confirmed reduction"} was {number(peakRelief)} kW. This snapshot does not establish coverage throughout the event.</p><p>Open Audit &amp; Limits for the timeline, early releases and receipts.</p></section>}
          <div className="analysis-grid">
            <OperationsChart forecast={forecast} recorded={state?.series ?? []} start={requestStart} end={requestEnd}
              request={planRequest} phase={state?.target_phase} refused={refused} />

            {state?.rebound && <section id="recharge" tabIndex={-1} className="panel recovery-panel"><Recovery model={state.rebound} />{state.rebound?.policies && <SolarScenarioLab key={eventId} eventId={eventId} phaseAware={state.rebound.kind === 'phase'} />}</section>}
          </div>
          {eventId && state?.rebound?.policies && <SecondShortage key={`second-shortage-${eventId}`} eventId={eventId} />}
          {state?.rebound?.policies && <OutageComparison key={`outage-comparison-${eventId}`} recovery={state.applied_recovery} busy={busy || !!data.publicReadOnly}
              phaseAware={state.rebound.kind === 'phase'} relief={state.delivery?.covered_minutes} apply={(policy, slots) => act(async () => {
                await api(`/events/${eventId}/recover`, {policy, slots, start_slot:state.applied_recovery?.slots ?? 0});
                setProof(null);
              }, 'Recovery saved. The next event starts with these battery levels.').then(ok => { if (ok) advance('[data-tour="apply-charge"]'); })} />}
          <details id="network-details" tabIndex={-1} className="panel block network-details">
            <summary>Network and transformer phases</summary>
            <section className="panel network-context" aria-label="Where this feeder fits">
              <div><h2>Where this feeder fits</h2><p>Electricity reaches homes through a distribution network. BrownIn explores decisions on the selected feeder.</p></div>
              <ol className="network-path" aria-label="Simplified electricity supply path"><li>Generation</li><li>Transmission</li><li>Substation</li><li className="network-current">Feeder {selected}</li><li>Transformers</li><li>Homes</li></ol>
              <p className="network-note">[SIM] This is a simplified supply path. Each feeder has two synthetic transformers. You can choose a transformer and phase constraint when creating an event. The DISCOM operates the local network; coordination and approval depend on the real system.</p>
            </section>
            <PhaseScenario feederId={selected} transformerId={transformer} eventState={state} />
          </details>
          <details id="fault-injection" tabIndex={-1} className="panel block"><summary>Failure Theatre [SIM]</summary><p>Inject a fault and inspect confirmed relief, repair tickets, and the safety case. After changing a charge, consent or medical record, step or close the event to see the simulated release.</p><div className="inline-actions"><button data-tour="gateway-loss" disabled={busy || data.publicReadOnly || !active || !state?.active_homes} onClick={() => fault('gateway_loss', 15).then(ok => { if (ok) advance('[data-tour="gateway-loss"]'); })}>Inject Gateway Loss (15 devices)</button><button disabled={busy || data.publicReadOnly || !eventId || !['proposed', 'approved', 'running'].includes(state?.status)} onClick={() => fault('stale_telemetry', 20)}>Inject Stale Telemetry (20 homes)</button><button disabled={busy || data.publicReadOnly || !active || !state?.active_homes} onClick={() => fault('missing_soc', 1)}>Remove one charge reading</button><button disabled={busy || data.publicReadOnly || !active || !state?.active_homes || !!state?.profile_model} onClick={() => fault('invalid_capacity', 1)}>Invalidate one battery capacity</button><button disabled={busy || data.publicReadOnly || !active || !state?.active_homes} onClick={() => fault('consent_loss', 1)}>Withdraw one consent</button><button disabled={busy || data.publicReadOnly || !active || !state?.active_homes} onClick={() => fault('medical_change', 1)}>Mark one medical protected</button><button disabled={busy || data.publicReadOnly || !eventId || !['proposed', 'approved', 'running'].includes(state?.status)} onClick={() => fault('medical_override', 1)}>Test Medical Override (Expect 403 Block)</button></div></details>
          {proposal && <section id="envelope-exclusions" tabIndex={-1} className="panel block"><h2>Envelope exclusions</h2><dl className="exclusions">{Object.entries(proposal.exclusions).map(([code, count]) => <div key={code}><dt>{code.replaceAll('_', ' ')}</dt><dd>{number(count as number, 0)}</dd></div>)}</dl></section>}
        </>}
        {view === 'Households' && <><div id="household-toolbar" className="toolbar"><label>Find household<input value={search} placeholder="Pseudonymous home ID" onChange={e => setSearch(e.target.value)} /></label><label>Filter<select value={filter} onChange={e => setFilter(e.target.value)}>{filters.map(([name, value]) => <option value={value} key={name}>{name}</option>)}</select></label><span>{number(visibleHomes.length, 0)} homes</span></div><div id="household-list" tabIndex={-1} className="household-layout"><section className="panel home-list"><table><thead><tr><th>Home</th><th>Battery</th><th>Turns</th><th>Envelope reason</th></tr></thead><tbody>{visibleHomes.map((h: Data) => <tr key={h.id} className={h.id === homeId ? 'chosen' : ''}><td><button aria-pressed={h.id === homeId} onClick={() => { setHomeId(h.id); advance('#household-toolbar'); }}>{h.id}</button></td><td>{chargeLabel(h.soc_est)}</td><td>{h.turns}</td><td>{h.exclusion_reason.replaceAll('_', ' ')}</td></tr>)}</tbody></table>{!visibleHomes.length && <p className="empty">No homes match these filters.</p>}</section>
          <aside id="household-preview" tabIndex={-1} className="phone" aria-label="Household mobile preview" lang={hindi ? 'hi' : 'en'}><div className="phone-screen">{home ? <><div className="phone-top"><b>BrownIn · {home.id}</b><button aria-pressed={hindi} onClick={() => setHindi(!hindi)}>{hindi ? 'English' : 'हिन्दी'}</button></div><HouseholdEvent participation={homeStatus?.info} unavailable={!!homeStatus?.failed || connected === false}
              hindi={hindi} protectedHome={!!(home.medical || home.critical_backup || !home.enrolled)} skipped={!!home.skipped}
              backedKw={home.backed_kw} disabled={busy || data.publicReadOnly || connected !== true}
              skip={() => { void act(() => command(`/homes/${home.id}/skip`), 'Household skip recorded. Any active relay has been released. [SIM]'); }} /><div className="phone-charge"><span>[SIM] {hindi ? 'आपकी बैटरी' : 'Your battery'}</span><h2>{chargeLabel(home.soc_est, hindi)}</h2></div>{validCharge(home.soc_est) && <progress max={1} value={home.soc_est} aria-label={hindi ? 'बैटरी चार्ज' : 'Battery state of charge'} />}<dl><div><dt>{hindi ? 'इस महीने की बारी' : 'Turns this month'}</dt><dd>{home.turns}</dd></div><div><dt>{hindi ? 'अर्जित क्रेडिट' : 'Earned credit'}</dt><dd>₹{number(home.credit, 2)}</dd></div></dl><section className="explanation"><h3>{hindi ? 'मुझे क्यों चुना या बाहर रखा गया?' : 'Participation status'}</h3><p>{(reasons[home.exclusion_reason] || reasons.ELIGIBLE)[hindi ? 1 : 0]}</p><code>{home.exclusion_reason}</code></section><details className="household-detail"><summary>{hindi ? "बैटरी की सेटिंग" : "Battery settings"}</summary><HouseholdPreferences key={home.id} home={home} disabled={busy || data.publicReadOnly} hindi={hindi}
            save={preferences => act(() => api(`/homes/${home.id}/preferences`, preferences), 'Household preferences saved. [SIM]')} /></details>
            </> : <div className="empty"><h2>Household preview</h2><p>Select a home to inspect its live reserve, credit and participation choice.</p></div>}</div></aside></div><EquipmentScenario home={home} readOnly={!!data.publicReadOnly} /><BatteryProfileLab home={home} /></>}
        {view === 'Field Work' && <>
          <section id="faults" tabIndex={-1} data-tour="faults" className="panel block">
            <h2>Job queue</h2>
            <p>{selected} · Simulated gateway faults</p>
            {!jobs.length ? <p>No repair jobs on this feeder. Run the gateway test in Operations to generate one.</p> :
              <ul className="field-jobs">{jobs.map(ticket => <li key={ticket.id}>
                <div><strong>{ticket.home_id} · Gateway lost</strong>
                  <small>{ticket.status} · relay {ticket.relay_state} (fail-safe)</small>
                  <small>Due {formatIST(ticket.due_ts * 1000)}</small></div>
                <button onClick={() => openJob(ticket)} aria-label={`Open job for ${ticket.home_id}`}>Open job</button>
              </li>)}</ul>}
          </section>
          <section id="commission" tabIndex={-1} data-tour="commission" className="panel block field-checks">
          <h2>Commissioning checklist</h2>
          <p>Select a household, mark the checks, then save them together. This is a simulated record.</p>
          {job && <p><strong>Repair job {job.id}</strong> · {job.home_id} <button className="product-link" onClick={() => inspectJobAudit(job)}>Open event audit</button></p>}
          <details className="relay-tools"><summary>Look up a demo relay</summary><p>Enter the identifier shown on the demo relay record. Lookup opens the household’s checklist.</p>
          <form className="relay-lookup" onSubmit={event => {
            event.preventDefault();
            const id = relayId.trim().toUpperCase().match(/^SIM-RELAY-(\d{4})$/)?.[1];
            const match = id && data.homes.find((row: Data) => row.id === `H-${id}`);
            if (!match) { setRelayError('Unknown demo relay on this feeder.'); return; }
            setHomeId(match.id); setJobId(null); setRelayError('');
          }}>
            <label>Demo relay identifier<input value={relayId} onChange={e => { setRelayId(e.target.value); setRelayError(''); }} placeholder="SIM-RELAY-0001" /></label>
            <button disabled={busy || !relayId.trim()}>Find relay</button>
          </form>
          {relayError && <p role="alert">{relayError}</p>}</details>
          <label>Household<select value={homeId} disabled={busy} onChange={e => { setHomeId(e.target.value); setJobId(null); }} >
            <option value="">Select a household</option>{data.homes.filter((h: Data) => h.enrolled || h.id === homeId).map((h: Data) => <option key={h.id}>{h.id}</option>)}
          </select></label>
          {home && <>
            <p className="field-relay-id">Demo relay <code>SIM-RELAY-{home.id.slice(2)}</code></p>
            <div className="checklist">{commissioning.map(([item, text]) => <label key={item}><input type="checkbox" disabled={busy || data.publicReadOnly} checked={draftChecks[item] ?? !!home.commissioning[item]} onChange={e => {
              const checked = e.target.checked;
              setCommissionDrafts(drafts => ({...drafts, [homeId]: {...drafts[homeId], [item]: checked}}));
            }} />{text}</label>)}</div>
            <div className="commission-actions">
              <button className="primary" disabled={busy || data.publicReadOnly || !Object.keys(changedChecks).length} onClick={() => {
                void act(() => api(`/homes/${homeId}/commissioning`, {checks: changedChecks, ...(job ? {ticket_id: job.id} : {})}), 'Commissioning checklist saved. [SIM]').then(ok => {
                  if (ok) setCommissionDrafts(drafts => {
                    const next = {...drafts};
                    delete next[homeId];
                    return next;
                  });
                });
              }}>Save checklist</button>
              {!!Object.keys(changedChecks).length && <span role="status">Unsaved changes</span>}
            </div>
          </>}
        </section></>}
        {view === 'Audit & Limits' && <>
          {auditEvent && <section className="session-strip" aria-label="Selected history event">
            <span><strong>{auditId} · {auditEvent.event.outcome}</strong>{auditEvent.event.request_end && ` · ${requestWindow(auditEvent.event.start, auditEvent.event.request_end)}`}</span>
            <button className="product-link" onClick={() => {
              setAuditEvent(null); setView(auditFromJob ? 'Field Work' : 'Operations');
              setActiveSection(auditFromJob ? 'commission' : 'recent-events'); setSectionJump(auditFromJob ? 'commission' : 'recent-events');
            }}>{auditFromJob ? "Back to repair job" : "Back to recent events"}</button>
          </section>}
          {auditFromJob && auditEvent && <section id="repair-audit" tabIndex={-1} className="panel block" aria-label="Repair audit">
            <h2>Repair audit</h2>
            {auditSafety ? <ul>{auditSafety.audit.filter((entry: Data) => entry.type === 'commissioning_checklist' ||
              (entry.type === 'release' && JSON.parse(entry.payload).reason === 'GATEWAY_LOSS')).filter((entry: Data) =>
                JSON.parse(entry.payload).home_id === homeId).map((entry: Data, index: number) => {
                  const record = JSON.parse(entry.payload);
                  return <li key={index}>{formatIST(entry.ts * 1000)} · {record.home_id} · {entry.type === 'release'
                    ? 'Gateway lost; relay returned to grid' : `Job ${record.ticket_id} checklist saved`}</li>;
                })}</ul> : <p role="status">{auditEvent.error ? 'Could not load the repair audit. Reopen it from the job.' : 'Loading the repair audit…'}</p>}
          </section>}
          <section className="panel block"><div className="section-title"><h2>Division software business case</h2>
            <button onClick={onDivision}>Open division business case <Icon name="right" /></button></div>
            <p>Review matched restoration, household settlement and a utility’s full cost before offering a licence.</p>
          </section>
          <section className="panel block" id="proof" tabIndex={-1} data-tour="proof"><h2>Can we reproduce this event?</h2>{auditEvent && <p><strong>{auditId}</strong> · {auditEvent.event.outcome}</p>}
            <p>Run the same operator actions on a fresh copy of the starting feeder. Your live event and household credits stay as they are.</p>
            <div className="inline-actions"><button data-tour="replay" disabled={busy || !auditReplay} onClick={() => act(async () => {
              const result = await api(`/events/${auditId}/verify-replay`, {});
              setProof({ eventId: auditId, ...result });
            }, 'Replay check finished.').then(ok => { if (ok) advance('[data-tour="replay"]'); })}>Verify replay</button>
            <button disabled={busy || !auditReplay} onClick={() => act(async () => download(await api(`/events/${auditId}/replay-package`), `${auditId}-replay.json`), 'Replay file downloaded.')}>Download replay file</button></div>
            {proof?.eventId && proof.eventId === auditId ? <><h3 role="status">{proof.matched ? 'Same actions, same results' : 'The results differ'}</h3>
            {proof.first_difference && <p>{proof.first_difference}</p>}
            <table><thead><tr><th>Event result</th><th>Original</th><th>Replay</th></tr></thead><tbody>
            {[['covered_minutes','Minutes fully covered'],['shifted_kwh','Energy shifted (kWh)'],['battery_debt_kwh','Battery energy owed (kWh)'],['receipts','Household receipts']].map(([key,label]) =>
              <tr key={key}><th>{label}</th><td>{number(proof.original[key], 2)}</td><td>{number(proof.replayed?.[key], 2)}</td></tr>)}</tbody></table>
            <p>Energy shifted covers the requested intervals. Battery energy owed also includes discharge losses and power supplied while homes waited to reconnect. The check compares each load reading, recharge curve and household receipt amount.</p></> : <p>Finish an event, then compare its recorded results with a fresh run.</p>}
          </section>
          <section id="safety-case" tabIndex={-1} className="panel block"><div className="section-title"><h2>Safety case {auditId ? `· ${auditId}` : ''} [SIM]</h2><button disabled={!auditSafety} onClick={() => download(auditSafety, `${auditId}-safety-case.json`)}>Download JSON</button></div>{auditSafety ? <><dl className="exclusions">{['seed', 'forecast_deficit_kw', 'confirmed_relief_kw', 'recommended_action', 'min_soc_margin', 'unknown_charge_readings', 'max_turns_after', 'failsafe_releases'].map(k => <div key={k}><dt>{k.replaceAll('_', ' ')}</dt><dd>{typeof auditSafety[k] === 'number' ? number(auditSafety[k], 3) : auditSafety[k] ?? 'No dispatch yet'}</dd></div>)}</dl><details><summary>Full SQLite evidence & replay log</summary><pre>{JSON.stringify(auditSafety, null, 2)}</pre></details>{!auditEvent && state?.rebound && <button className="product-link" onClick={() => {
            setView('Operations'); setActiveSection('recharge'); setTour(null); setSectionJump('recharge');
          }}>Open recharge comparison in Operations <Icon name="right" /></button>}</> : <p className="empty">{auditEvent ? (auditEvent.error ? 'Could not load this event’s audit. Reopen it from recent events.' : 'Loading event audit…') : 'Create and propose an event in Operations to generate its safety case.'}</p>}</section>
          {(!auditEvent || auditId === eventId) && eventId && ['closed','aborted'].includes(state?.status) && <BusinessCase key={eventId} eventId={eventId} open={tourTarget === '[data-tour="business-case"]'} onDivision={onDivision} />}
          <section className="panel block" id="service-evidence" tabIndex={-1} data-tour="service-evidence">
            <h2>Recovery and service limits [SIM]</h2>
            <ServiceEvidence expanded={tourTarget === '[data-tour="service-evidence"]'} />
          </section>
          <EvidenceMatrix />
          <TwoEventEvidence />
          <MatchedEvidence />
          <section id="fairness" tabIndex={-1} className="panel block"><details><summary>Fixed-seed fairness counterfactual [SIM]</summary><p>A separate fixed experiment. These results do not change with the monthly scenario selector. Turn Gini and blackout counts use separate axes.</p><div className="chart"><ResponsiveContainer width="100%" height={280}><BarChart data={data.evidence.counterfactual}><CartesianGrid vertical={false} /><XAxis dataKey="policy" /><YAxis yAxisId="gini" domain={[0, 1]} /><YAxis yAxisId="blackouts" orientation="right" /><Tooltip /><Legend /><Bar yAxisId="gini" dataKey="turn_gini" name="Turn Gini" fill="#216d60" /><Bar yAxisId="blackouts" dataKey="household_blackouts" name="Household Blackouts [SIM]" fill="#b84936" /></BarChart></ResponsiveContainer></div></details></section>
          <section id="receipts" tabIndex={-1} data-tour="receipts" className="panel block"><div className="section-title"><h2>Receipts & Verification</h2><button data-tour="verify" disabled={busy} onClick={() => act(async () => { setVerification(await api('/receipts/verify')); }, 'Hash chain verification completed.').then(ok => { if (ok) advance('[data-tour="verify"]'); })}>Verify Hash Chain</button></div>{verification && <p role="status" className={verification.valid ? '' : 'unsafe'}>{verification.valid ? 'VALID' : 'TAMPERING DETECTED'} · {number(verification.checked, 0)} receipts checked</p>}<p>[SIM] ₹{number(data.credits.total_credit, 2)} earned · {number(data.credits.total_kwh, 3)} kWh across all credited intervals, including staged reconnection, at the demo rate of ₹8/kWh.</p>{data.receipts.length ? <div className="table-wrap"><table><thead><tr><th>Home</th><th>kWh</th><th>Minutes</th><th>Credit</th><th>Receipt hash</th></tr></thead><tbody>{data.receipts.map((r: Data) => <tr key={r.id}><td>{r.home_id}</td><td>{number(r.kwh_shifted, 3)}</td><td>{r.minutes}</td><td>₹{number(r.credit, 2)}</td><td><code title={r.receipt_hash}>{r.receipt_hash.slice(0, 16)}…</code></td></tr>)}</tbody></table></div> : <p className="empty">No delivery receipts yet. Step an approved event, then close it to settle confirmed energy.</p>}</section>
          <section id="scorecard" tabIndex={-1} className="panel block"><h2>Pilot-Readiness Scorecard</h2><dl className="scorecard"><div><dt>Controller & Simulation Evidence</dt><dd>{data.evidence.scorecard.controller} · <a href={`${API}/evidence`} target="_blank" rel="noreferrer">Invariant / API check evidence</a></dd></div><div><dt>Physical Inverter / Lab Evidence</dt><dd>{data.evidence.scorecard.physical_inverter}</dd></div><div><dt>Shadow-Mode Feeder / Field Evidence</dt><dd>{data.evidence.scorecard.shadow_mode}</dd></div></dl><p>Recorded verification: {data.evidence.verification.timestamp ? formatIST(data.evidence.verification.timestamp) : 'Unavailable'} · {data.evidence.verification.pytest_passed_count == null ? 'Test count unavailable' : `${data.evidence.verification.pytest_passed_count} Python tests passed`} · source {data.evidence.verification.source_matches ? 'matches' : 'does not match or is unavailable'}.</p><p>Deployed commit: {data.evidence.verification.deployment_commit || 'Not supplied by host'} · Tested source fingerprint: <code>{data.evidence.verification.source_fingerprint || 'Unavailable'}</code></p><p>Test results describe the saved verification run. A matching fingerprint links its source to this API; physical and field tests remain unverified.</p></section>
          <section className="panel block" id="pilot-path" tabIndex={-1} data-tour="pilot-path">
            <h2>From study to utility pilot</h2>
            <p>Indicative timing after access and approval. The DISCOM retains operational control.</p>
            <ol className="pilot-gates">
              <li><h3>1. Establish the baseline</h3><p><strong>Weeks 1–4 · DISCOM and study team</strong><br/>Obtain feeder data and equipment quotes. Agree a matched timer baseline, fallback plan and cost threshold.</p></li>
              <li><h3>2. Qualify equipment</h3><p><strong>Weeks 5–10 · OEM and independent lab</strong><br/>Check switching, reserve, loss of communications and metering. Run shadow mode and compare with the agreed baseline before any live control.</p></li>
              <li><h3>3. Run an approved pilot</h3><p><strong>Months 3–6 · DISCOM and consenting households</strong><br/>Measure local relief, recovery and household outcomes. Stop on a reserve, consent, recovery or protection breach.</p></li>
              <li><h3>4. Decide on renewal</h3><p><strong>After the pilot · DISCOM procurement</strong><br/>Review independent results and full costs. Renew or expand only if the verified benefit clears the agreed hurdle.</p></li>
            </ol>
          </section>
          <section id="limits" tabIndex={-1} className="panel block limits"><h2>Honest Limits</h2>
            <p>BrownIn simulates switching and charging. Field measurements, equipment validation and deployment approval are still required.</p>
            <details><summary>Full assumptions and limitations</summary><ul>{data.evidence.limits.split('\n').filter((line: string) => line.startsWith('- ')).map((line: string) => <li key={line}>{line.slice(2)}</li>)}</ul></details></section>
        </>}
      </>}
      {!referenceOpen && data && tour !== null && <Walkthrough index={tour} busy={busy}
        action={tourActions.has(tourTarget)}
        hint={walkthroughHint()}
        move={offset => go(tour + offset)} exit={() => setTour(null)} />}
      <footer>BrownIn [SIM] · Local synthetic evidence. Physical and field validation remain untested.</footer>
    </main>
  </div>;
}
const batteryTypes: Record<string, [string, string]> = {
  tubular: ['Tubular lead-acid', 'ट्यूब्युलर लेड-एसिड'],
  flat_plate: ['Flat-plate lead-acid', 'फ्लैट-प्लेट लेड-एसिड'],
  vrla_gel: ['Sealed lead-acid (VRLA / gel)', 'सीलबंद लेड-एसिड (VRLA / जेल)'],
  lifepo4: ['Lithium iron phosphate (LiFePO₄)', 'लिथियम आयरन फॉस्फेट (LiFePO₄)'],
  lead_acid: ['Lead-acid (subtype unspecified)', 'लेड-एसिड (उपप्रकार अज्ञात)'],
  lithium_ion: ['Lithium-ion (subtype unspecified)', 'लिथियम-आयन (उपप्रकार अज्ञात)'],
};

function HouseholdPreferences({home, disabled, hindi, save}: {
  home: Data; disabled: boolean; hindi: boolean;
  save: (preferences: {critical_backup: boolean; battery_type: string | null}) => Promise<boolean | undefined>;
}) {
  const savedType = !!batteryTypes[home.battery_type] ? home.battery_type : '';
  const [draft, setDraft] = useState<{critical_backup: boolean; battery_type: string} | null>(null);
  const selection = draft ?? {critical_backup: !!home.critical_backup, battery_type: savedType};
  const changed = selection.critical_backup !== !!home.critical_backup || selection.battery_type !== savedType;
  return <section className="household-preferences">
    <h3>{hindi ? 'बैटरी की प्राथमिकताएँ' : 'Battery preferences'}</h3>
    <label className="critical-backup"><input type="checkbox" checked={selection.critical_backup} disabled={disabled}
      onChange={event => setDraft({...selection, critical_backup: event.target.checked})} />
      {hindi ? 'ज़रूरी बैकअप के लिए आरक्षित रखें' : 'Keep for critical backup'}</label>
    <p>{hindi ? 'सहेजने पर बैटरी कार्यक्रम से बाहर होगी।' : 'Saving opts this home out, even during an event.'}</p>
    <label>{hindi ? 'बैटरी का प्रकार' : 'Battery type'}<select value={selection.battery_type} disabled={disabled}
      onChange={event => setDraft({...selection, battery_type: event.target.value})}>
      <option value="">{hindi ? 'अज्ञात' : 'Unknown'}</option>
      {Object.entries(batteryTypes).map(([type, labels]) => <option key={type} value={type}>{labels[hindi ? 1 : 0]}</option>)}
    </select></label>
    <p>{hindi ? 'यह चयन उपकरण का सत्यापन नहीं है।' : 'Used in future equipment checks. Verification is still required.'}</p>
    <button disabled={disabled || !changed} onClick={async () => {
      if (await save({...selection, battery_type: selection.battery_type || null})) setDraft(null);
    }}>{hindi ? 'प्राथमिकताएँ सहेजें' : 'Save battery preferences'}</button>
  </section>;
}

const ist = new Intl.DateTimeFormat('en-GB', { timeZone: 'Asia/Kolkata', day: '2-digit',
  month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
function formatIST(value: string | number) { return `${ist.format(new Date(value))} IST`; }

function Metric({ label, value, detail }: { label: string; value: string; detail: string }) { return <article className="summary"><span>{label}</span><h2>{value}</h2><p>{detail}</p></article>; }
function ReboundChart({ points }: { points: Data[] }) { return <div className="chart"><ResponsiveContainer width="100%" height={230}><ComposedChart data={points}><CartesianGrid vertical={false} /><XAxis dataKey="minute" unit=" min" /><YAxis unit=" kW" /><Tooltip /><Legend /><Line dataKey="unstaggered_rebound_kw" name="Unstaggered Rebound" stroke="#b84936" /><Line dataKey="staggered_rebound_kw" name="Staggered Rebound" stroke="#216d60" /></ComposedChart></ResponsiveContainer></div>; }
function download(data: Data, name: string) { const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' })); const link = document.createElement('a'); link.href = url; link.download = name; link.click(); URL.revokeObjectURL(url); }

const chargingPolicies = [
  ['immediate', 'Immediate', '#ad4636'],
  ['staggered', 'Staggered', '#715297'],
  ['feeder_aware', 'Feeder-aware', '#14745d'],
] as const;

function Recovery({ model }: { model: Data }) {
  if (!model.policies) return <section data-tour="recovery"><h3>Archived recharge estimate [SIM]</h3><ReboundChart points={model.curve} /></section>;
  if (model.kind === 'phase') return <section data-tour="recovery">
    <h3>Compare recharge by phase [SIM]</h3>
    <p>Batteries need {number(model.battery_debt_kwh,2)} kWh. Replacing it would require {number(model.grid_required_kwh,2)} kWh from the grid at the assumed efficiency.</p>
    <p>Immediate starts all chargers together. Staggered starts four groups 15 minutes apart. Phase-aware charging shares available capacity on all three phases. The model assumes each charger's phase shares match the home's backed load.</p>
    <div className="table-wrap"><table><thead><tr><th>Policy</th><th>Peak A</th><th>Peak B</th><th>Peak C</th><th>Any phase above limit</th><th>Grid energy</th><th>Battery still owed</th></tr></thead>
      <tbody>{chargingPolicies.map(([key,label]) => { const row=model.policies[key]; return <tr key={key}><th>{key === 'feeder_aware' ? 'Phase-aware' : label}</th>{['A','B','C'].map(p => <td key={p}>{number(row.phase_peaks_kw[p])} kW</td>)}<td>{row.overload_minutes} min</td><td>{number(row.grid_kwh,2)} kWh</td><td>{number(row.remaining_kwh,2)} kWh</td></tr>})}</tbody></table></div>
    <DeadlineComparison model={model} />
    <p>Four-hour projection in 15-minute steps. Limits are A {number(model.limits_kw.A)}, B {number(model.limits_kw.B)}, C {number(model.limits_kw.C)} kW. Assumed background load moves from the saved phase load to 90% of each limit over an hour. A phase may already exceed its limit before charging. This is a simulation, not electrical protection or measured charger behaviour.</p>
  </section>;
  return <section data-tour="recovery">
    <h3>Compare battery recharge [SIM]</h3>
    <p>After reconnection, batteries need {number(model.battery_debt_kwh, 2)} kWh to replace what they used.
      {model.profile_model ? 'With the assumed battery-specific efficiencies' : 'At 90% charging efficiency'} this takes {number(model.grid_required_kwh, 2)} kWh from the grid.</p>
    <p>Immediate starts every charger together. Staggered starts four groups 15 minutes apart.
      Feeder-aware shares the spare capacity each interval.</p>
    <div className="chart"><ResponsiveContainer width="100%" height={260}><ComposedChart data={model.curve}>
      <CartesianGrid vertical={false} /><XAxis dataKey="minute" unit=" min" /><YAxis unit=" kW" /><Tooltip /><Legend />
      <Line dataKey="baseline_kw" name="Other demand" stroke="#777" dot={false} />
      <Line dataKey="limit_kw" name="Feeder limit" stroke="#222" strokeDasharray="5 3" dot={false} />
      {chargingPolicies.map(([key, label, color]) => <Line key={key} type="stepAfter" dataKey={key} name={label} stroke={color} dot={false} />)}
    </ComposedChart></ResponsiveContainer></div>
    <div className="table-wrap"><table><thead><tr><th>Charging policy</th><th>Peak load</th><th>Above limit</th><th>Grid energy</th><th>Battery debt after 4 h</th></tr></thead>
      <tbody>{chargingPolicies.map(([key, label]) => { const row = model.policies[key]; return <tr key={key}><th>{label}</th><td>{number(row.peak_kw)} kW</td><td>{row.overload_minutes} min</td><td>{number(row.grid_kwh, 2)} kWh</td><td>{number(row.remaining_kwh, 2)} kWh</td></tr>; })}</tbody></table></div>
    {model.solar_scenario && <><h4>How much charging overlaps grid solar surplus?</h4>
      <p>Compare the same shortage and charging schedules. The sunny case assumes grid solar surplus from noon to 14:00 IST. The cloudy case assumes none. Homes draw from the feeder and need no rooftop panels. Timing alone cannot establish the electricity source.</p>
      <div className="table-wrap"><table><thead><tr><th>Policy</th><th>Sunny: inside / outside</th><th>Cloudy: inside / outside</th><th>Battery still owed</th></tr></thead>
      <tbody>{chargingPolicies.map(([key,label]) => { const row=model.policies[key]; return <tr key={key}><th>{label}</th>
        <td>{number(row.sunny_inside_kwh,2)} / {number(row.grid_kwh-row.sunny_inside_kwh,2)} kWh</td>
        <td>0 / {number(row.grid_kwh,2)} kWh</td><td>{number(row.remaining_kwh,2)} kWh</td></tr>; })}</tbody></table></div></>}
    <DeadlineComparison model={model} />
    <p>Four-hour projection after all homes reconnect. Other demand falls from the feeder limit to 90% over one hour. Each charger is capped at its home's backed load{model.profile_model ? ' and its illustrative profile limit' : ''}. Projected charging does not advance the event clock or restore stored charge.</p>
  </section>;
}


function DeadlineComparison({ model }: { model: Data }) {
  const rows=chargingPolicies.map(([key,label]) => ({key,label, data:model.policies[key]?.deadlines}))
    .filter(row => row.data);
  if (!rows.length) return null;
  return <section className="deadline-comparison">
    <h4>Household recharge deadlines [SIM]</h4>
    <p>For homes that used battery energy and have a saved deadline, compare whether the battery energy used in this event is replaced by their deadline. Deadlines start after all homes reconnect. A missed deadline means energy remained at that time, even if it was restored later.</p>
    <div className="table-wrap"><table><thead><tr><th>Policy</th><th>Met / set</th><th>Missed</th><th>No deadline</th></tr></thead><tbody>
      {rows.map(row => <tr key={row.key}><th>{model.kind === 'phase' && row.key === 'feeder_aware' ? 'Phase-aware' : row.label}</th><td>{row.data.known ? `${row.data.met} / ${row.data.known}` : 'Not assessed'}</td><td>{row.data.known ? row.data.missed : '—'}</td><td>{row.data.unknown}</td></tr>)}
    </tbody></table></div>
    <details><summary>See homes and deadlines</summary>
      {rows.map(row => <div key={row.key}><h4>{model.kind === 'phase' && row.key === 'feeder_aware' ? 'Phase-aware' : row.label}</h4>
        {row.data.homes.length ? <div className="table-wrap"><table><thead><tr><th>Home</th><th>Deadline</th><th>Result</th><th>Energy still owed at deadline</th></tr></thead><tbody>
          {row.data.homes.map((item: Data) => <tr key={item.home}><td>{item.home}</td><td>{item.deadline_minutes} min</td><td>{item.met ? 'Met' : 'Missed'}</td><td>{number(item.remaining_kwh,2)} kWh</td></tr>)}
        </tbody></table></div> : <p>No participating home has a saved deadline.</p>}
      </div>)}
    </details>
    <p>These are projections from immediately after the event, not recorded household outcomes. Applied recharge is reported separately below. All inputs and results are simulated.</p>
  </section>;
}

function OutageComparison({ recovery, busy, apply, relief, phaseAware }: {
  recovery?: Data; busy: boolean; relief?: number; phaseAware?: boolean; apply: (policy: string, slots: number) => void;
}) {
  const [choice, setChoice] = useState('feeder_aware');
  const [duration, setDuration] = useState(8);
  const [selected, setSelected] = useState('');
  const elapsed = recovery?.slots ?? 0;
  const slots = Math.min(duration, 16 - elapsed);
  const homes: Data[] = recovery?.homes ?? [];
  const home = homes.find(row => row.home === selected) ?? homes[0];
  return <section id="home-backup" tabIndex={-1} className="panel block outage-panel"><h2>If the power fails again</h2>
    <p>Choose how to recharge after the first event. Advancing time saves each battery level for the next event on this feeder.</p>
    <label>Charging policy <select disabled={busy || elapsed > 0} value={recovery?.policy ?? choice} onChange={e => setChoice(e.target.value)}>
      {chargingPolicies.map(([key,label]) => <option key={key} value={key}>{phaseAware && key === 'feeder_aware' ? 'Phase-aware' : label}</option>)}</select></label>
    {elapsed < 16 && <label> Advance by <select disabled={busy} value={slots} onChange={e => setDuration(Number(e.target.value))}>
      {[...new Set([1,4,8,16].map(n => Math.min(n,16-elapsed)))].map(n => <option key={n} value={n}>{n*15} min</option>)}</select></label>}
    <button data-tour="apply-charge" disabled={busy || elapsed === 16} onClick={() => apply(recovery?.policy ?? choice,slots)}>Apply recharge</button>
    <div data-tour="outage-result">{recovery ? <>
      <p>After {elapsed*15} minutes, chargers have drawn {number(recovery.grid_kwh,2)} kWh. Batteries still need {number(recovery.remaining_kwh,2)} kWh.</p>
      {recovery.inside_window_kwh != null && <p>Of the grid energy drawn so far, {number(recovery.inside_window_kwh,2)} kWh fell inside the assumed solar-surplus window and {number(recovery.outside_window_kwh,2)} kWh fell outside it.</p>}
      {home ? <><label>Participating home <select value={home.home} onChange={e => setSelected(e.target.value)}>
        {homes.map(row => <option key={row.home}>{row.home}</option>)}</select></label>
        <p>During the first event, homes covered the shortage for {number(relief)} minutes. If power fails now, this home can run its {number(home.load_kw*1000,0)} W backed load for <strong>{number(home.brownin_minutes,0)} minutes</strong> before reaching its {number((home.reserve_fraction ?? .30)*100,0)}% reserve.</p>
        <p>Ordinary backup gives {number(home.ordinary_minutes,0)} minutes at the same load. Helping the feeder used {number(Math.max(0,home.ordinary_minutes-home.brownin_minutes),0)} minutes of that backup after recharge.</p>
        {home.deadline_status && <p>Recharge deadline: {home.deadline_minutes == null ? 'not set for this event' : `${home.deadline_minutes} minutes after reconnection — ${home.deadline_status}`}.{home.deadline_status === 'missed' && <> At the deadline, {number(home.deadline_remaining_kwh,2)} kWh remained.</>}</p>}
        <small>Both estimates start from the same pre-event charge and use the same reserve. Ordinary backup assumes the first shortage left this home on grid supply with its battery idle. The second outage is a constant-load simulation.</small>
      </> : <p>No household supplied battery energy during this event.</p>}
    </> : <p>Apply recharge to see how much backup each participating home would have during another outage.</p>}</div>
  </section>;
}

function Alternatives({ delivery, target, rebound }: { delivery: Data; target: number; rebound?: Data }) {
  const [flex, setFlex] = useState(10);
  const intervals: number[] = delivery.interval_kw ?? [];
  const rows = [
    { name: 'Ordinary backup', power: intervals.map(() => 0), battery: 0 },
    { name: 'Delay flexible loads', power: intervals.map(() => Math.min(target, flex)), battery: 0 },
    { name: 'BrownIn', power: intervals, battery: delivery.shifted_kwh },
  ];
  return <section className="panel block" id="alternatives" tabIndex={-1} data-tour="alternatives">
    <h2>Compare ways to meet this shortage [SIM]</h2>
    <p>Compare the same {number(target)} kW request over {intervals.length * 15} completed minutes. Change the assumed flexible load to see when delaying appliances could cover it.</p>
    <label>Flexible load available (kW) <input type="number" min="0" max="10000" value={flex} onChange={e => setFlex(Math.max(0, Math.min(10000, Number(e.target.value) || 0)))} /></label>
    {intervals.length ? <div className="table-wrap"><table><thead><tr><th>Response</th><th>Minutes fully covered</th><th>Unmet energy</th><th>Household battery energy</th><th>Recharge above limit</th></tr></thead>
      <tbody>{rows.map(row => <tr key={row.name}><th>{row.name}</th><td>{row.power.filter(kw => target > 0 && kw + 1e-9 >= target).length * 15} min</td><td>{number(row.power.reduce((sum, kw) => sum + Math.max(0, target - kw) * .25, 0),2)} kWh</td><td>{number(row.battery,2)} kWh</td><td>{row.name === 'BrownIn' ? rebound?.policies ? `${rebound.policies.feeder_aware.overload_minutes} min (feeder-aware projection)` : 'Close event to project' : '0 min assumed'}</td></tr>)}</tbody></table></div> : <p>Step the event to compare completed intervals.</p>}
    <p>Flexible load is an illustrative, fully available assumption. Delayed appliance energy and its later restart are excluded. BrownIn values are simulated delivery from this event; battery energy here is energy supplied to loads during the request.</p>
  </section>;
}

function PhaseScenario({ feederId, transformerId, eventState }: { feederId: string; transformerId: string; eventState?: Data | null }) {
  const [network, setNetwork] = useState<Data | null>(null);
  const [failed, setFailed] = useState(false);
  const [phase, setPhase] = useState('A');
  useEffect(() => {
    let current = true;
    setNetwork(null); setFailed(false);
    api(`/feeders/${feederId}/network${transformerId ? `?transformer_id=${encodeURIComponent(transformerId)}` : ''}`).then(result => { if (current) setNetwork(result); })
      .catch(() => { if (current) setFailed(true); });
    return () => { current = false; };
  }, [feederId, transformerId]);
  return <section className="panel block phase-scenario" data-tour="phase-scenario">
    <h2>Explore a transformer phase [SIM]</h2>
    <p>This example uses saved synthetic inputs for {network?.sample_homes ?? 'the'} homes on the transformer selected in event setup. A phase is one part of a three-phase supply. A shortage on one phase needs relief on that same phase.</p>
    {failed ? <p>Phase scenario unavailable. Check the selected transformer’s inputs and API connection.</p> : !network ? <p>Loading scenario…</p> :
      <><p>{network.hierarchy.state} · {network.hierarchy.discom} · {network.hierarchy.substation} · {feederId} · {network.hierarchy.transformer}</p>
      <div className="table-wrap"><table><thead><tr><th>Phase</th><th>Load</th><th>Limit</th><th>Shortage</th><th>Mapped upper bound</th><th>Eligible homes</th><th>Eligible power</th><th>Trial plan power</th><th>Shortfall after trial</th></tr></thead>
      <tbody>{network.phases.map((p: Data) => { const plan=network.plans.find((item: Data) => item.phase === p.phase); return <tr key={p.phase}><th>{p.phase}</th><td>{number(p.load_kw)} kW</td><td>{number(p.limit_kw)} kW</td><td>{number(p.shortage_kw)} kW</td><td>{number(p.mapped_backed_kw)} kW</td><td>{plan ? number(plan.eligible_mapped_homes,0) : '—'}</td><td>{plan ? `${number(plan.eligible_mapped_kw)} kW` : '—'}</td><td>{plan ? `${number(plan.planned_phase_kw)} kW` : '—'}</td><td>{plan ? `${number(plan.remaining_kw)} kW` : '—'}</td></tr>; })}</tbody></table></div>
      <p>Mapped upper bound includes ineligible homes. Eligible power passes simulated checks; the trial plan selects from those homes. Shortfall after trial is the shortage minus trial plan power, floored at zero. These are estimates, not measured delivery.</p>
      {eventState && <div className="phase-plan"><h3>Current event phase estimate · {eventState.phase_transformer_id ?? 'unknown transformer'}</h3>{eventState.phase_estimate ? <><p>{['A','B','C'].map(p => `${p}: ${number(eventState.phase_estimate.estimated_kw[p])} kW`).join(' ? ')}</p><p>{eventState.phase_estimate.unmapped_confirmed_homes} reported-open homes are outside this transformer’s saved phase mapping or have unknown phase data. These estimates use synthetic mappings saved when the event was created, not phase measurements.</p></> : <p>This older event has no saved phase mapping. Create a new event to see an estimate.</p>}</div>}
      <label>Explore a phase plan <select value={phase} onChange={e => setPhase(e.target.value)}><option>A</option><option>B</option><option>C</option></select></label>
      {network.plans.filter((p: Data) => p.phase === phase).map((plan: Data) => <div key={plan.phase} className="phase-plan" aria-live="polite"><h3>Phase {plan.phase} planning estimate</h3><p>{plan.status === 'no_shortage' ? 'No shortage is assumed on this phase.' : <>The model estimates {number(plan.eligible_mapped_kw)} kW from {plan.eligible_mapped_homes} eligible mapped homes. A trial plan selects {plan.selected_homes} homes for {number(plan.planned_phase_kw)} kW and leaves {number(plan.remaining_kw)} kW uncovered, matching the table above.</>}</p></div>)}
      <p>Each phase plan is independent. A multi-phase home may appear in more than one plan, so do not add their results. Eligibility uses current simulated battery and consent data. Plans do not send commands.</p>
      <p>{network.unknown_or_unverified_homes} homes have unknown or unverified phase mappings and are excluded. Backed load is an illustrative upper bound, not eligible or confirmed relief. The trial plan does not affect event dispatch. Limits, loads and mappings are synthetic and do not model voltage or protection.</p></>}
  </section>;
}


function BatteryProfileLab({ home }: { home?: Data }) {
  const [profile, setProfile] = useState('lead_acid');
  const [source, setSource] = useState('example');
  const [health, setHealth] = useState('0.8');
  const [temperature, setTemperature] = useState('1');
  const [uncertainty, setUncertainty] = useState('0.07');
  const [wear, setWear] = useState('');
  const [comparison, setComparison] = useState<Data[]>([]);
  const [result, setResult] = useState<Data | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let current = true;
    setResult(null); setComparison([]); setFailed(false);
    if (source === 'household' && !home) {
      return () => { current = false; };
    }
    const hasInputs = home && typeof home.battery_nameplate_kwh === 'number' &&
      home.battery_nameplate_kwh > 0 && home.battery_nameplate_kwh <= 100 &&
      typeof home.soc_est === 'number' && home.soc_est >= 0 && home.soc_est <= 1 &&
      typeof home.backed_kw === 'number' && home.backed_kw > 0 && home.backed_kw <= 100;
    const homeProfile = batteryTypes[home?.battery_type] ? home?.battery_type : 'unknown';
    const inputs = source === 'household'
      ? {profile: hasInputs ? homeProfile : 'unknown',
         ...(hasInputs ? {capacity_kwh:home.battery_nameplate_kwh, soc:home.soc_est, backed_kw:home.backed_kw} : {})}
      : {profile};
    const assumptions = {usable_fraction:Number(health), temperature_factor:Number(temperature),
      uncertainty:Number(uncertainty), wear_cost_per_kwh:wear === '' ? null : Number(wear)};
    const request = api('/battery/compare', {...inputs, ...assumptions});
    const comparisonRequest = source === 'example'
      ? Promise.all(['lead_acid','lithium_ion'].map(kind => api('/battery/compare', {profile:kind, ...assumptions})))
      : Promise.resolve([]);
    Promise.all([request, comparisonRequest])
      .then(([data, rows]) => { if (current) { setResult(data); setComparison(rows); } })
      .catch(() => { if (current) setFailed(true); });
    return () => { current = false; };
  }, [source, profile, health, temperature, uncertainty, wear, home?.id, home?.battery_type,
      home?.battery_nameplate_kwh, home?.soc_est, home?.backed_kw]);
  return <section className="panel block battery-lab" id="battery-lab" tabIndex={-1} data-tour="battery-lab">
    <h2>Explore battery differences [SIM]</h2>
    <p>Compare an example or a selected synthetic household without changing its data or any event. Profile values are illustrative assumptions, not verified equipment specifications.</p>
    <div className="battery-controls">
      <label>Comparison source<select value={source} onChange={e => setSource(e.target.value)}>
        <option value="example">Example battery</option><option value="household">Selected household</option>
      </select></label>
      {source === 'example' && <label>Battery type<select value={profile} onChange={e => setProfile(e.target.value)}>
        {Object.entries(batteryTypes).map(([type, [label]]) => <option key={type} value={type}>{label}</option>)}<option value="unknown">Unknown</option>
      </select></label>}
      <label>Remaining usable capacity<select value={health} onChange={e => setHealth(e.target.value)}>
        <option value="1">100% of rated capacity</option><option value="0.8">80% of rated capacity</option><option value="0.6">60% of rated capacity</option>
      </select></label>
      <label>Temperature capacity factor<select value={temperature} onChange={e => setTemperature(e.target.value)}>
        <option value="1">100% assumed available</option><option value="0.8">80% assumed available</option><option value="0.6">60% assumed available</option>
      </select></label>
      <label>Charge uncertainty<select value={uncertainty} onChange={e => setUncertainty(e.target.value)}>
        <option value="0.03">3 percentage points</option><option value="0.07">7 percentage points</option><option value="0.15">15 percentage points</option>
      </select></label>
      <label>Assumed wear cost<select value={wear} onChange={e => setWear(e.target.value)}>
        <option value="">Not estimated</option><option value="0">₹0 / battery kWh</option><option value="1">₹1 / battery kWh</option><option value="5">₹5 / battery kWh</option><option value="10">₹10 / battery kWh</option>
      </select></label>
    </div>
    {result?.model_family && <p>This subtype uses the generic {result.model_family === 'lead_acid' ? 'lead-acid' : 'lithium-ion'} simulation parameters. Actual limits depend on the battery and inverter model.</p>}
    {source === 'household' ? <p>{home ? <>Selected home {home.id}: {batteryTypes[home.battery_type]?.[0] ?? 'battery type unknown'}; {home.battery_age_months == null ? 'age unknown' : `synthetic age ${home.battery_age_months} months`}. Its synthetic rated capacity, estimated charge and backed load are used when available.</> : 'Select a home in the table above to compare its battery.'} The age shown does not calculate battery health.</p> : <p>Example inputs: 2 kWh rated capacity, 80% estimated charge and a 0.2 kW backed load.</p>}
    <p>Both comparisons use the selected uncertainty, a 30% reserve and a one-hour request. Capacity and temperature factors are user-chosen assumptions, not calculated from age or a temperature reading.</p>
    {source === 'household' && !home ? null : failed ? <p role="status">Battery comparison unavailable. Check the API connection.</p> : !result ? <p role="status">Calculating comparison…</p> : result.status === 'unknown' ?
      <p role="status"><b>Cannot estimate.</b> Battery type or required input is unknown, so this comparison cannot estimate eligibility.</p> :
      <div className="battery-result" role="status"><p><b>{result.eligible ? 'Example passes' : 'Example does not pass'} the one-hour check.</b> {result.reason}</p>
      <dl className="exclusions">
        <div><dt>Assumed usable capacity</dt><dd>{number(result.effective_capacity_kwh,2)} kWh</dd></div>
        <div><dt>Estimated backup above reserve</dt><dd>{number(result.backup_minutes,0)} min</dd></div>
        <div><dt>Discharge / charge efficiency</dt><dd>{number(result.discharge_efficiency*100,0)}% / {number(result.charge_efficiency*100,0)}%</dd></div>
        <div><dt>Assumed discharge / charge limit</dt><dd>{number(result.max_discharge_kw,1)} / {number(result.max_charge_kw,1)} kW</dd></div>
        <div><dt>Grid energy to replace one-hour use</dt><dd>{result.grid_recharge_kwh == null ? 'Not estimated' : `${number(result.grid_recharge_kwh,2)} kWh`}</dd></div>
        <div><dt>Assumed wear cost for one hour</dt><dd>{result.assumed_wear_cost == null ? 'Not estimated' : `₹${number(result.assumed_wear_cost,2)}`}</dd></div>
      </dl></div>}
    {source === 'example' && comparison.length > 0 && <div className="table-wrap"><h3>Same example across profiles</h3><table><thead><tr><th>Assumed profile</th><th>One-hour check</th><th>Backup above reserve</th><th>Grid recharge energy</th><th>Assumed wear cost</th></tr></thead><tbody>
      {comparison.map(row => <tr key={row.profile}><th>{row.label}</th><td>{row.eligible ? 'Pass' : 'Does not pass'}</td><td>{number(row.backup_minutes,0)} min</td><td>{row.grid_recharge_kwh == null ? 'Not estimated' : `${number(row.grid_recharge_kwh,2)} kWh`}</td><td>{row.assumed_wear_cost == null ? 'Not estimated' : `₹${number(row.assumed_wear_cost,2)}`}</td></tr>)}
    </tbody></table></div>}
    <p>The wear cost is the selected hypothetical rate multiplied by battery energy removed for the one-hour request. It excludes electricity, installation and other costs and is not a prediction of battery life or a payment. No wear cost is estimated if no rate is chosen or the request fails.</p>
    <p>Backup is a constant-load estimate. Real charge, temperature, ageing, inverter limits and battery wear require equipment-specific data. Events use common battery assumptions unless illustrative profiles are enabled. Neither mode uses validated equipment specifications.</p>
  </section>;
}


function EquipmentScenario({ home, readOnly }: { home?: Data; readOnly: boolean }) {
  const [info, setInfo] = useState<Data | null>(null);
  const [inverter, setInverter] = useState('');
  const [solar, setSolar] = useState('');
  const [reserve, setReserve] = useState('');
  const [deadline, setDeadline] = useState('');
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');
  const current = useRef<string | undefined>(undefined);
  current.current = home?.id;
  useEffect(() => {
    let alive = true;
    setInfo(null); setError(''); setPending(false);
    setInverter(''); setSolar(''); setReserve(''); setDeadline('');
    if (home) api(`/homes/${home.id}/equipment`).then(data => {
      if (!alive) return;
      setInfo(data);
      setInverter(data.equipment.inverter_status ?? '');
      setSolar(data.equipment.rooftop_solar == null ? '' : data.equipment.rooftop_solar ? 'yes' : 'no');
      setReserve(data.equipment.reserve_fraction == null ? '' : String(data.equipment.reserve_fraction));
      setDeadline(data.equipment.recovery_deadline_minutes == null ? '' : String(data.equipment.recovery_deadline_minutes));
    }).catch(() => { if (alive) setError('Could not load the simulated equipment record.'); });
    return () => { alive = false; };
  }, [home?.id, home?.skipped, home?.medical, home?.enrolled]);
  async function save() {
    if (!home) return;
    const id = home.id;
    setPending(true); setError('');
    try {
      const data = await api(`/homes/${id}/equipment`, {
        inverter_status:inverter || null, rooftop_solar:solar === '' ? null : solar === 'yes',
        reserve_fraction:reserve === '' ? null : Number(reserve),
        recovery_deadline_minutes:deadline === '' ? null : Number(deadline),
      });
      if (current.current === id) setInfo(data);
    } catch (e) {
      if (current.current === id) setError((e as Error).message);
    } finally {
      if (current.current === id) setPending(false);
    }
  }
  return <section className="panel block equipment-scenario" id="equipment-scenario" tabIndex={-1} data-tour="equipment-scenario">
    <h2>Household equipment scenario [SIM]</h2>
    <p>Record example equipment details for a selected home. Save changes to update the information check. New events can optionally use these assumptions for simulated checks. Saved changes never alter an existing event and are not evidence of a real installation. Set an optional recharge deadline before creating an event to compare charging policies.</p>
    {!home ? <p>Select a household above to inspect its scenario.</p> : <>
      <p>Selected home {home.id}. Its modelled backed load is {number(home.backed_kw, 2)} kW. A rooftop system is not required for the battery scenario.</p>
      <div className="battery-controls">
        <label>Inverter compatibility<select value={inverter} disabled={pending || !info} onChange={e => setInverter(e.target.value)}>
          <option value="">Unknown</option><option value="compatible">Assumed compatible</option><option value="incompatible">Assumed incompatible</option>
        </select></label>
        <label>Rooftop solar<select value={solar} disabled={pending || !info} onChange={e => setSolar(e.target.value)}>
          <option value="">Unknown</option><option value="yes">Assumed present</option><option value="no">Assumed absent</option>
        </select></label>
        <label>Household reserve preference<select value={reserve} disabled={pending || !info} onChange={e => setReserve(e.target.value)}>
          <option value="">Unknown</option><option value="0.3">30%</option><option value="0.4">40%</option><option value="0.5">50%</option><option value="0.6">60%</option>
        </select></label>
        <label>Recharge deadline after reconnection<select value={deadline} disabled={pending || !info} onChange={e => setDeadline(e.target.value)}>
          <option value="">Not set</option><option value="15">15 minutes</option><option value="30">30 minutes</option><option value="60">1 hour</option><option value="120">2 hours</option><option value="180">3 hours</option><option value="240">4 hours</option>
        </select></label>
      </div>
      <button disabled={pending || !info || readOnly} onClick={save}>Save scenario</button>
      {error && <p role="alert">{error}</p>}
      {info && <div className="battery-result" role="status"><p><b>{info.information_complete ? 'Saved scenario information is complete.' : 'Saved scenario needs attention.'}</b></p>
        {info.issues.length > 0 && <ul>{info.issues.map((issue: string) => <li key={issue}>{issue}</li>)}</ul>}
      </div>}
      <p>This information check does not test equipment or guarantee battery reserve. New events may use the saved assumptions only when equipment checks are selected.</p>
    </>}
  </section>;
}


function SolarScenarioLab({ eventId, phaseAware }: { eventId: string; phaseAware: boolean }) {
  const [peak, setPeak] = useState('10');
  const [rooftop, setRooftop] = useState('0.5');
  const [start, setStart] = useState('4');
  const [cloudy, setCloudy] = useState('0.25');
  const [uncertainty, setUncertainty] = useState('0.25');
  const [result, setResult] = useState<Data | null>(null);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');
  async function compare() {
    setPending(true); setError(''); setResult(null);
    const first=Number(start), amount=Number(peak);
    const signal=Array.from({length:16}, (_, i) => i >= first && i < first + 8 ? amount : 0);
    try {
      setResult(await api(`/events/${eventId}/solar-schedule`,
        {surplus_kw:signal, rooftop_surplus_kw:Number(rooftop), window_start:first, cloudy_fraction:Number(cloudy), forecast_uncertainty:Number(uncertainty)}));
    } catch (e) { setError((e as Error).message); }
    finally { setPending(false); }
  }
  function clear(change: () => void) { change(); setResult(null); setError(''); }
  const invalid=peak.trim()==='' || !Number.isFinite(Number(peak)) || Number(peak)<0 || Number(peak)>10000 || rooftop.trim()==='' || !Number.isFinite(Number(rooftop)) || Number(rooftop)<0 || Number(rooftop)>100;
  return <details className="solar-lab" id="solar-lab" tabIndex={-1} data-tour="solar-lab">
    <summary>Compare solar-aware recharge [SIM]</summary>
    <p>Simulate four hours of recharge from the completed event. Alternating participants are assigned rooftop solar for this comparison. Charging uses local surplus first and uses grid headroom for solar and deadline-driven charging.</p>
    <div className="solar-controls">
      <label>Assumed surplus (kW)<input type="number" min="0" max="10000" step="1" value={peak} disabled={pending} onChange={e => clear(() => setPeak(e.target.value))} /></label>
      <label>Sunny rooftop surplus per solar home (kW)<input type="number" min="0" max="100" step="0.1" value={rooftop} disabled={pending} onChange={e => clear(() => setRooftop(e.target.value))} /></label>
      <label>Window starts after reconnection<select value={start} disabled={pending} onChange={e => clear(() => setStart(e.target.value))}>
        <option value="0">Immediately</option><option value="4">After 1 hour</option><option value="8">After 2 hours</option>
      </select></label>
      <label>Cloudy surplus compared with sunny<select value={cloudy} disabled={pending} onChange={e => clear(() => setCloudy(e.target.value))}>
        <option value="0">0%</option><option value="0.25">25%</option><option value="0.5">50%</option><option value="1">100%</option>
      </select></label>
      <label>Forecast reduction for lower case<select value={uncertainty} disabled={pending} onChange={e => clear(() => setUncertainty(e.target.value))}>
        <option value="0">0%</option><option value="0.25">25%</option><option value="0.5">50%</option><option value="1">100%</option>
      </select></label>
    </div>
    <button disabled={pending || invalid} onClick={compare}>Compare solar scenarios</button>
    {invalid && <p role="status">Enter grid surplus between 0 and 10,000 kW and rooftop surplus between 0 and 100 kW.</p>}
    {error && <p role="alert">{error}</p>}
    {result && result.scenarios.map((row: Data) => <section key={row.weather}>
      <h3>{row.weather}</h3>
      <p>{phaseAware ? 'Phase peaks' : 'Feeder peak'}: {Object.entries(row.network_peaks_kw).map(([key,value]) => `${key} ${number(value as number,2)} kW`).join(' · ')}. Above limit: {row.overload_minutes} min (includes existing demand).</p>
      <div className="table-wrap"><table><thead><tr><th>Household group</th><th>Rooftop to charger</th><th>Grid import</th><th>Of which assumed grid solar</th><th>Battery still owed</th><th>Saved deadlines missed</th></tr></thead>
        <tbody>{row.groups.map((group: Data) => <tr key={String(group.rooftop)}>
          <th>{group.rooftop ? 'With rooftop' : 'Without rooftop'} ({group.homes})</th>
          <td>{number(group.rooftop_kwh,2)} kWh</td><td>{number(group.grid_kwh,2)} kWh</td>
          <td>{number(group.grid_solar_kwh,2)} kWh</td><td>{number(group.remaining_kwh,2)} kWh</td>
          <td>{group.saved_deadlines ? `${group.deadlines_missed} / ${group.saved_deadlines}` : 'None saved'}</td>
        </tr>)}</tbody></table></div>
    </section>)}
    <RooftopLab />
    <p>Each case recalculates charging with its supplied signal. A lower forecast is a sensitivity case. Grid solar is an assumed shared budget, and rooftop surplus is measured after other home loads in the model. Homes without saved deadlines use the end of the four-hour window as a planning target. Future headroom may run out and cause missed deadlines. This projection leaves saved battery levels intact.</p>
  </details>;
}


function RooftopLab() {
  const [debt, setDebt] = useState('1');
  const [charger, setCharger] = useState('0.5');
  const [solar, setSolar] = useState('0.5');
  const [start, setStart] = useState('4');
  const [result, setResult] = useState<Data | null>(null);
  const [error, setError] = useState('');
  const [pending, setPending] = useState(false);
  const valid = [debt, charger, solar].every(value => value.trim() !== '' && Number.isFinite(Number(value)) && Number(value) >= 0 && Number(value) <= 100) && Number(debt) > 0 && Number(charger) > 0;
  function change(action: () => void) { action(); setResult(null); setError(''); }
  async function compare() {
    setPending(true); setResult(null); setError('');
    try {
      setResult(await api('/battery/rooftop-comparison', {debt_kwh:Number(debt), charger_kw:Number(charger),
        charge_efficiency:0.9, solar_surplus_kw:Array.from({length:16}, (_, i) => i >= Number(start) && i < Number(start)+8 ? Number(solar) : 0)}));
    } catch (e) { setError((e as Error).message); } finally { setPending(false); }
  }
  return <section className="rooftop-lab"><h4>One-home rooftop charging example [SIM]</h4>
    <p>Explore a separate four-hour example. Enter energy the battery needs and surplus rooftop power left after the home's other loads. Set surplus to zero for a home without rooftop solar.</p>
    <div className="solar-controls">
      <label>Battery energy to restore (kWh)<input type="number" min="0.01" max="100" step="0.1" value={debt} disabled={pending} onChange={e => change(() => setDebt(e.target.value))} /></label>
      <label>Charger limit (kW)<input type="number" min="0.01" max="100" step="0.1" value={charger} disabled={pending} onChange={e => change(() => setCharger(e.target.value))} /></label>
      <label>Rooftop surplus (kW)<input type="number" min="0" max="100" step="0.1" value={solar} disabled={pending} onChange={e => change(() => setSolar(e.target.value))} /></label>
      <label>Two-hour surplus starts<select value={start} disabled={pending} onChange={e => change(() => setStart(e.target.value))}><option value="0">Immediately</option><option value="4">After 1 hour</option><option value="8">After 2 hours</option></select></label>
    </div>
    <button disabled={pending || !valid} onClick={compare}>Compare one-home charging</button>
    {!valid && <p role="status">Use positive battery energy and charger values, and a non-negative surplus. Each must be at most 100.</p>}
    {error && <p role="alert">{error}</p>}
    {result && <div className="table-wrap"><table><thead><tr><th>Charging choice</th><th>Grid drawn</th><th>Rooftop used</th><th>Restored to battery</th><th>Still needed after 4 h</th></tr></thead><tbody>{result.policies.map((row: Data) => <tr key={row.policy}><th>{row.policy === 'grid_only' ? 'Grid only' : row.policy === 'solar_then_grid' ? 'Rooftop first, grid fills gap' : 'Rooftop only'}</th><td>{number(row.grid_kwh,2)} kWh</td><td>{number(row.rooftop_kwh,2)} kWh</td><td>{number(row.restored_kwh,2)} kWh</td><td>{number(row.remaining_kwh,2)} kWh</td></tr>)}</tbody></table></div>}
    <p>Assumes a compatible charger, a fixed 90% charging efficiency, and no feeder or phase limit. Surplus is available only to this home; unused power is not tracked. This example is not linked to the saved household, event projection or applied recovery. It does not establish measured generation or solar use.</p>
  </section>;
}


function UtilityResponse({ eventId, phase, intervalCount }: { eventId: string; phase?: string; intervalCount: number }) {
  const [capacity, setCapacity] = useState('10');
  const [delay, setDelay] = useState('15');
  const [ramp, setRamp] = useState('');
  const [adjustments, setAdjustments] = useState<string[]>(() => Array(intervalCount).fill('0'));
  const [result, setResult] = useState<Data | null>(null);
  const [error, setError] = useState('');
  const [pending, setPending] = useState(false);
  useEffect(() => { setResult(null); setError(''); setAdjustments(Array(intervalCount).fill('0')); }, [intervalCount]);
  const validRamp = ramp.trim() === '' || (Number.isFinite(Number(ramp)) && Number(ramp) >= 0 && Number(ramp) <= 10000);
  const validAdjustments = adjustments.length === intervalCount && adjustments.every(value => value.trim() !== '' && Number.isFinite(Number(value)) && Number(value) >= -10000 && Number(value) <= 10000);
  const valid = validRamp && validAdjustments && capacity.trim() !== '' && Number.isFinite(Number(capacity)) && Number(capacity) >= 0 && Number(capacity) <= 10000;
  async function compare() {
    setPending(true); setResult(null); setError('');
    try { setResult(await api(`/events/${eventId}/utility-response`, {capacity_kw:Number(capacity), delay_minutes:Number(delay), shortfall_adjustments_kw:adjustments.map(Number), response_ramp_kw_per_interval:ramp.trim() === '' ? null : Number(ramp)})); }
    catch (e) { setError((e as Error).message); } finally { setPending(false); }
  }
  return <section className="panel block" id="utility-response" tabIndex={-1} data-tour="utility-response">
    <h2>What if the utility needs another response? [SIM]</h2>
    <p>Explore a hypothetical {phase ? `phase ${phase}` : 'feeder'} shortage using recorded simulated delivery. Set an increase or decrease for each interval, then compare an independent response. Its delay starts at the first interval with a shortfall.</p>
    <div className="solar-controls"><label>Assumed response capacity (kW)<input type="number" min="0" max="10000" step="1" value={capacity} disabled={pending} onChange={e => { setCapacity(e.target.value); setResult(null); }} /></label>
      <label>Response delay<select value={delay} disabled={pending} onChange={e => { setDelay(e.target.value); setResult(null); }}><option value="0">0 min</option><option value="15">15 min</option><option value="30">30 min</option><option value="45">45 min</option><option value="60">60 min</option></select></label><label>Maximum response increase per 15 min (kW)<input type="number" min="0" max="10000" step="1" placeholder="No ramp cap" value={ramp} disabled={pending} onChange={e => { setRamp(e.target.value); setResult(null); }} /></label></div>
    <div className="solar-controls">{adjustments.map((value, index) => <label key={index}>Shortage change at {index * 15} min (kW)<input type="number" min="-10000" max="10000" step="1" value={value} disabled={pending} onChange={e => { const next=adjustments.slice(); next[index]=e.target.value; setAdjustments(next); setResult(null); }} /></label>)}</div>
    <p>Zero keeps the original request; positive values increase it and negative values decrease it, down to zero. Values are assumptions and do not change the event.</p>
    <button disabled={pending || !valid} onClick={compare}>Compare response</button>
    {!valid && <p role="status">Enter valid capacity and ramp values from 0 to 10,000 kW, and interval changes from −10,000 to 10,000 kW.</p>}
    {error && <p role="alert">{error}</p>}
    {result && <><div className="summary-cards"><Metric label="Scenario shortfall" value={`${number(result.shortfall_kwh,2)} kWh`} detail="Unmet energy before the assumed response" /><Metric label="Assumed response" value={`${number(result.response_kwh,2)} kWh`} detail="Hypothetical energy applied to the shortfall" /><Metric label="Still uncovered" value={`${number(result.remaining_kwh,2)} kWh`} detail="Shortfall remaining after the response" /><Metric label="Fully covered" value={`${number(result.covered_minutes)} min`} detail="Completed intervals covered by both responses" /></div>
      <div className="table-wrap"><table><thead><tr><th>Interval starts</th><th>Scenario request</th><th>Recorded simulated delivery</th><th>Scenario shortfall</th><th>Assumed response</th><th>Still uncovered</th></tr></thead><tbody>{result.intervals.map((row: Data) => <tr key={row.minute}><th>{row.minute} min</th><td>{number(row.request_kw,2)} kW</td><td>{number(row.delivered_kw,2)} kW</td><td>{number(row.shortfall_kw,2)} kW</td><td>{number(row.response_kw,2)} kW</td><td>{number(row.remaining_kw,2)} kW</td></tr>)}</tbody></table></div></>}
    <p>This is a retrospective what-if, not a dispatch or guarantee. The response becomes available after the chosen delay, including on the target phase if applicable. An optional ramp cap limits its upward change each 15-minute interval; response can fall immediately. No fuel, costs, physical dynamics, voltage or protection are modelled. Results use recorded simulated delivery, not measured relief.</p>
  </section>;
}


function downloadMatchedCsv(result: Data, scenario: string) {
  const columns=['seed','policy','events','unserved_kwh','shortage_minutes','shifted_kwh','reserve_violations','household_blackouts','turn_gini','max_turns'];
  const text=[columns.join(','), ...result.runs.map((row: Data) => columns.map(key => String(row[key])).join(','))].join('\n');
  const url=URL.createObjectURL(new Blob([text],{type:'text/csv;charset=utf-8'}));
  const link=document.createElement('a');link.href=url;link.download=`matched-${scenario}.csv`;link.click();URL.revokeObjectURL(url);
}

function MatchedEvidence() {
  const [scenario, setScenario] = useState('reference');
  const [result, setResult] = useState<Data | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  async function run() {
    setLoading(true); setError(''); setResult(null);
    try { setResult(await api(`/evidence/matched-month?scenario=${encodeURIComponent(scenario)}`)); }
    catch (e) { setError((e as Error).message); } finally { setLoading(false); }
  }
  return <section className="panel block" id="matched-evidence" tabIndex={-1} data-tour="matched-evidence"><h2>Compare the same simulated months [SIM]</h2>
    <p>Three policies use the same three seeds, household samples and generated events. Choose a scenario and compare average outcomes over the three months.</p>
    <label>Scenario<select value={scenario} disabled={loading} onChange={e => {setScenario(e.target.value);setResult(null);}}><option value="reference">Reference</option><option value="low_participation">Low participation</option><option value="reduced_capacity">Reduced battery capacity</option><option value="poor_communications">Poor communications</option></select></label>
    <div className="inline-actions"><button disabled={loading} onClick={run}>{loading ? 'Calculating…' : 'Run matched comparison'}</button><button disabled={!result} onClick={() => { if (result) download(result, `matched-${scenario}.json`); }}>Download inputs and results</button><button disabled={!result} onClick={() => { if (result) downloadMatchedCsv(result,scenario); }}>Download per-seed CSV</button></div>
    {error && <p role="alert">{error}</p>}
    {result && <><div className="table-wrap"><table><thead><tr><th>Policy</th><th>Unserved energy</th><th>Shortage time</th><th>Battery energy to loads</th><th>Reserve violations</th><th>Participation Gini</th></tr></thead><tbody>{result.summaries.map((row: Data) => <tr key={row.policy}><th>{row.policy === 'baseline' ? 'No intervention' : row.policy === 'naive' ? 'Naive dispatch' : 'BrownIn policy'}</th><td>{number(row.mean_unserved_kwh,2)} kWh</td><td>{number(row.mean_shortage_minutes,0)} min</td><td>{number(row.mean_shifted_kwh,2)} kWh</td><td>{number(row.mean_reserve_violations,1)}</td><td>{number(row.mean_turn_gini,3)}</td></tr>)}</tbody></table></div><p>Seeds: {result.seeds.join(', ')}. The JSON includes seeds, parameters, results and source fingerprint; the CSV contains per-seed results. Verify the JSON locally with the documented replay command.</p></>}
    <p>Unserved energy is the modelled household load not served during tripped intervals. Shortage time is modelled tripped time. The baseline assumes every event interval trips. Reserve violations count homes below the model reserve across events. Gini describes distribution of turns among enrolled non-medical homes.</p>
    <p>Important: this monthly model resets battery charge at every event. It does not model phase constraints, recharge, renewable input or real outages. The comparison is not measured reliability or proof of avoided outages.</p>
  </section>;
}


function signedOutcome(value: number) {
  return `${value < 0 ? 'Loss ' : value > 0 ? 'Surplus ' : ''}₹${number(Math.abs(value),2)}`;
}

function BusinessCase({ eventId, open, onDivision }: { eventId: string; open: boolean; onDivision: () => void }) {
  const fields = [['credit_rate','Household credit (₹/kWh)','8'],['energy_rate','Electricity cost (₹/kWh)','8'],['wear_rate','Battery wear (₹/battery kWh)','1'],['benefit_rate','Utility value (₹/kWh delivered)','10'],['fee','Aggregator fee (₹/event)','100'],['annual_events','Events per year','20'],['install','Installation cost (₹)','50000'],['lifetime','Installation life (years)','5'],['om','Annual operation and verification (₹)','5000'],['firm_kw','Assumed firm capacity (kW)','30'],['cost_low_factor','Low cost multiplier (0–1)','0.5'],['cost_high_factor','High cost multiplier (1–10)','1.5']] as const;
  const [costDimension,setCostDimension]=useState('all');
  const [values,setValues]=useState<Record<string,string>>(() => Object.fromEntries(fields.map(([k,,v]) => [k,v])));
  const [result,setResult]=useState<Data | null>(null);const [error,setError]=useState('');const [pending,setPending]=useState(false);
  const valid=fields.every(([k]) => values[k].trim() !== '' && Number.isFinite(Number(values[k])) && Number(values[k]) >= 0) && Number(values.lifetime)>0 && Number(values.cost_low_factor)<=1 && Number(values.cost_high_factor)>=1 && Number(values.cost_high_factor)<=10;
  async function run(){setPending(true);setError('');setResult(null);try{setResult(await api(`/events/${eventId}/business-case`,{...Object.fromEntries(fields.map(([k])=>[k,Number(values[k])])),cost_dimension:costDimension}));}catch(e){setError((e as Error).message);}finally{setPending(false);}}
  return <section id="business-case" tabIndex={-1} className="panel block" data-tour="business-case">
    <h2>Legacy dispatch economics</h2>
    <p>Stress-test payments for repeating this simulated discharge event. Receipt credits use a demo rate of ₹8/kWh. The editable rates below are planning assumptions, and firm capacity is assumed.</p>
    <button className="product-link" onClick={onDivision}>View the proposed Division software contract <Icon name="right" /></button>
    <details className="legacy-calculator" open={open}>
      <summary>Open dispatch stress test</summary>
    <div className="business-actions">
      <label>Cost to vary
        <select value={costDimension} disabled={pending} onChange={e => { setCostDimension(e.target.value); setResult(null); }}>
          <option value="all">All costs together</option><option value="install">Installation</option>
          <option value="om">Operation and verification</option><option value="energy">Electricity for losses</option><option value="wear">Battery wear</option>
        </select>
      </label>
      <button className="primary" disabled={!valid || pending} onClick={run}>{pending ? 'Calculating…' : 'Calculate illustrative economics'}</button>
    </div>
    <details className="business-assumptions">
      <summary>Edit financial assumptions</summary>
      <div className="battery-controls">{fields.map(([key, label]) => <label key={key}>{label}
        <input type="number" min="0" step="any" value={values[key]} disabled={pending} onChange={e => { setValues({...values, [key]: e.target.value}); setResult(null); }} />
      </label>)}</div>
    </details>
    {!valid && <p role="status">Check the financial assumptions before calculating.</p>}
    {error && <p role="alert">{error}</p>}
  {result && <><p>This event delivered {number(result.delivered_kwh,2)} kWh. Restoring {number(result.battery_kwh,2)} battery kWh is projected to draw {number(result.grid_kwh,2)} kWh; incremental energy above direct grid supply is {number(result.incremental_loss_kwh,2)} kWh.</p><div className="table-wrap"><table><thead><tr><th>Program size</th><th>Delivered per event</th><th>Assumed firm capacity</th><th>Events/year</th><th>DISCOM net</th><th>Aggregator net</th><th>Household net</th><th>Combined net</th><th>Break-even events/year</th><th>Cost / assumed firm kW-year</th></tr></thead><tbody>{result.cases.map((row:Data)=><tr key={row.name}><th>{row.name} ({number(row.size_factor,1)}×)</th><td>{number(row.delivered_per_event_kwh,2)} kWh</td><td>{number(row.assumed_firm_kw,2)} kW</td><td>{number(row.events,1)}</td><td>{signedOutcome(row.utility_net)}</td><td>{signedOutcome(row.aggregator_net)}</td><td>{signedOutcome(row.household_net)}</td><td>{signedOutcome(row.combined_net)}</td><td>{row.break_even_events == null ? 'Not achievable' : number(row.break_even_events,1)}</td><td>{row.cost_per_firm_kw_year == null ? 'Unavailable' : `₹${number(row.cost_per_firm_kw_year,2)}`}</td></tr>)}</tbody></table></div><p>Combined break-even: {result.break_even_events == null ? 'not achievable with these per-event assumptions' : `${number(result.break_even_events,1)} events per year`}. Cost per firm kW-year uses assumed capacity, not measured firm performance.</p><button onClick={() => download(result, 'brownin-legacy-dispatch-economics.json')}>Download signed calculation</button><h3>What if costs change?</h3><p>At base program size and event frequency, vary the selected cost using the multipliers above. All other costs, credits, fees, utility value and capacity remain unchanged.</p><div className="table-wrap"><table><thead><tr><th>Cost case</th><th>Cost multiplier</th><th>DISCOM net / year</th><th>Aggregator net / year</th><th>Household net / year</th><th>Combined net / year</th><th>Break-even events / year</th><th>Cost / assumed firm kW-year</th></tr></thead><tbody>{result.cost_sensitivity.map((row:Data)=><tr key={row.name}><th>{row.name}</th><td>{number(row.cost_factor,2)}×</td><td>{signedOutcome(row.utility_net)}</td><td>{signedOutcome(row.aggregator_net)}</td><td>{signedOutcome(row.household_net)}</td><td>{signedOutcome(row.combined_net)}</td><td>{row.break_even_events == null ? 'Not achievable' : number(row.break_even_events,1)}</td><td>{row.cost_per_firm_kw_year == null ? 'Unavailable' : `₹${number(row.cost_per_firm_kw_year,2)}`}</td></tr>)}</tbody></table></div></>}
  <p>Low and high program-size cases assume 50% and 150% of this event’s delivered energy, battery energy, losses and firm capacity. Events per year, per-event fee, rates and total fixed costs stay the same. This linear scaling is hypothetical; it is not a new simulation or a measured participation estimate. Credits and aggregator fees are transfers between stakeholders and cancel in combined net. Households bear the assumed incremental electricity and wear costs. Installation is spread evenly over its assumed life; financing, taxes and other costs are excluded. No real payment or utility benefit is established.</p>    </details>
  </section>;
}


function SecondShortage({eventId}:{eventId:string}) {
 const [slots,setSlots]=useState('4');const [extra,setExtra]=useState('0');const [data,setData]=useState<Data|null>(null);const [error,setError]=useState('');const [busy,setBusy]=useState(false);
 const valid=extra.trim()!=='' && Number.isFinite(Number(extra)) && Number(extra)>=0 && Number(extra)<=10000;
 async function run(){setBusy(true);setError('');setData(null);try{setData(await api(`/events/${eventId}/second-shortage`,{slots:Number(slots),additional_shortage_kw:Number(extra)}));}catch(e){setError((e as Error).message);}finally{setBusy(false);}}
 return <section className="panel block" id="second-shortage" tabIndex={-1} data-tour="second-shortage"><h2>What if another shortage arrives? [SIM]</h2><p>Compare two recharge schedules from the same saved end-of-event battery levels. The second shortage lasts 15 minutes and starts before any further charging.</p>
 <div className="solar-controls"><label>Time to recharge<select value={slots} onChange={e=>{setSlots(e.target.value);setData(null);}}><option value="0">No time</option><option value="2">30 minutes</option><option value="4">1 hour</option><option value="8">2 hours</option><option value="16">4 hours</option></select></label><label>Extra assumed shortage from cloud or forecast error (kW)<input type="number" min="0" max="10000" value={extra} onChange={e=>{setExtra(e.target.value);setData(null);}} /></label></div><div className="inline-actions"><button disabled={busy || !valid} onClick={run}>Compare second shortage</button><button disabled={!data} onClick={() => { if (data) download(data, `${eventId}-second-shortage.json`); }}>Download comparison</button></div>{error && <p role="alert">{error}</p>}
 {data && <><p>Second request: {number(data.target_kw)} kW for 15 minutes.</p><div className="table-wrap"><table><thead><tr><th>Recharge policy</th><th>Grid energy</th><th>Recharge peak</th><th>Above limit</th><th>Battery debt</th><th>Deadlines met / missed / pending / unknown</th><th>Eligible power</th><th>Second shortfall</th><th>Unmet reduction</th></tr></thead><tbody>{data.policies.map((row:Data)=><tr key={row.policy}><th>{row.policy==='immediate'?'Immediate':data.target_phase?'Phase-aware':'Feeder-aware'}</th><td>{number(row.grid_kwh,2)} kWh</td><td>{row.phase_peaks_kw ? ['A','B','C'].map(p => `${p}: ${number(row.phase_peaks_kw[p])}`).join(' / ') + ' kW' : row.recharge_peak_kw == null ? 'Not started' : `${number(row.recharge_peak_kw)} kW`}</td><td>{row.above_limit_minutes} min</td><td>{number(row.debt_kwh,2)} kWh</td><td>{row.deadlines.met} / {row.deadlines.missed} / {row.deadlines.pending} / {row.deadlines.unknown}</td><td>{number(row.eligible_kw)} kW</td><td>{number(row.second_shortfall_kw)} kW</td><td>{number(row.second_gap_kwh,2)} kWh</td></tr>)}</tbody></table></div></>}
 <p>This read-only what-if uses recorded first-event participants, assumes the same household loads and available devices, and carries charge through modelled recharge. It does not send commands or change saved charge. Extra shortage is an assumed supply gap, not measured solar generation. The unmet reduction is a power-gap estimate, not household energy not served. Phase events use frozen synthetic load shares for both backed load and charging; phase peaks show A / B / C. Deadlines count whether each participating battery had recovered its first-event debt by its saved deadline, if that deadline has occurred. Nonparticipants and subsequent recharge are excluded. The download contains anonymous simulated participant inputs and can be recomputed locally using the matching source. A match does not verify the assumptions.</p></section>;
}


function TwoEventEvidence(){
 const [tracePolicy,setTracePolicy]=useState('brownin');const [recoverySlots,setRecoverySlots]=useState('4');const [gatewayLoss,setGatewayLoss]=useState('0');const [enrol,setEnrol]=useState('0.5');const [cloud,setCloud]=useState('5');const [data,setData]=useState<Data|null>(null);const [error,setError]=useState('');const [busy,setBusy]=useState(false);
 async function run(){setBusy(true);setError('');try{setData(await api(`/evidence/two-event?enrollment=${enrol}&solar_drop_kw=${cloud}&recovery_slots=${recoverySlots}&mid_event_loss_fraction=${gatewayLoss}`));}catch(e){setError((e as Error).message);}finally{setBusy(false);}}
 return <section id="two-event" tabIndex={-1} className="panel block"><h2>Two shortages, one battery history [SIM]</h2><p>Compare the same synthetic homes, starting charge and two shortages. Charge carries from the first shortage through the selected recharge time into the second shortage.</p><div className="solar-controls"><label>Enrolled fraction<select value={enrol} onChange={e=>{setEnrol(e.target.value);setData(null);}}><option value="0.25">25%</option><option value="0.5">50%</option><option value="0.75">75%</option></select></label><label>Assumed extra second shortage (kW)<input type="number" min="0" max="100" value={cloud} onChange={e=>{setCloud(e.target.value);setData(null);}} /></label><label>Time before second shortage<select value={recoverySlots} onChange={e=>{setRecoverySlots(e.target.value);setData(null);}}><option value="0">No recharge time</option><option value="2">30 minutes</option><option value="4">1 hour</option><option value="8">2 hours</option></select></label><label>Gateway loss during first shortage<select value={gatewayLoss} onChange={e=>{setGatewayLoss(e.target.value);setData(null);}}><option value="0">None</option><option value="0.3">30% assumed to fail</option></select></label></div><button disabled={busy || cloud.trim()==='' || !Number.isFinite(Number(cloud)) || Number(cloud)<0 || Number(cloud)>100} onClick={run}>Run two-event comparison</button>{error && <p role="alert">{error}</p>}
 {data && <><div className="table-wrap"><table><thead><tr><th>Policy</th><th>First unmet reduction</th><th>Recharge grid energy</th><th>Recharge peak</th><th>Second unmet reduction</th><th>Second reserve violations</th><th>One-hour deadline misses</th><th>Gateway releases</th><th>Debt after second</th></tr></thead><tbody>{data.policies.map((r:Data)=><tr key={r.policy}><th>{r.policy==='baseline'?'No intervention':r.policy==='naive'?'Naive / immediate':'Reserve-aware / feeder-aware'}</th><td>{number(r.events[0].unmet_reduction_kwh,2)} kWh</td><td>{number(r.recharge_grid_kwh,2)} kWh</td><td>{r.recharge_peak_kw==null?'Not modelled':`${number(r.recharge_peak_kw)} kW`}</td><td>{number(r.events[1].unmet_reduction_kwh,2)} kWh</td><td>{r.events[1].reserve_violations}</td><td>{r.one_hour_deadline_misses==null?'Not assessed':r.one_hour_deadline_misses}</td><td>{r.mid_event_releases}</td><td>{number(r.debt_after_second_kwh,2)} kWh</td></tr>)}</tbody></table></div><h3>Follow the battery through both shortages</h3><p>The chart shows energy still to be replaced in the batteries, at the end of each 15-minute interval. Minutes 0–60 are the first shortage; recharge then lasts {data.recovery_slots * 15} minutes, followed by the second one-hour shortage. Debt is battery energy used but not yet restored; policies can use different amounts.</p><div className="chart" role="img" aria-label="Battery energy to restore during two simulated shortages and recharge"><ResponsiveContainer width="100%" height={260}><ComposedChart data={data.policies[0].timeline.map((point:Data,i:number)=>({minute:point.minute_end,baseline:data.policies[0].timeline[i].debt_kwh,naive:data.policies[1].timeline[i].debt_kwh,brownin:data.policies[2].timeline[i].debt_kwh}))}><CartesianGrid vertical={false}/><XAxis dataKey="minute" unit=" min"/><YAxis unit=" kWh"/><Tooltip/><Legend/><Line isAnimationActive={false} dataKey="baseline" name="No intervention" stroke="#718077" dot={false}/><Line isAnimationActive={false} dataKey="naive" name="Naive / immediate" stroke="#b84936" dot={false}/><Line isAnimationActive={false} dataKey="brownin" name="Reserve-aware / feeder-aware" stroke="#16804d" dot={false} strokeWidth={2}/></ComposedChart></ResponsiveContainer></div><details><summary>Inspect each 15-minute interval</summary><label>Policy<select value={tracePolicy} onChange={e=>setTracePolicy(e.target.value)}><option value="baseline">No intervention</option><option value="naive">Naive / immediate</option><option value="brownin">Reserve-aware / feeder-aware</option></select></label><div className="table-wrap"><table><thead><tr><th>Interval ends</th><th>Stage</th><th>Requested reduction</th><th>Delivered reduction</th><th>Unmet reduction</th><th>Charging power</th><th>Feeder load during recharge</th><th>Battery debt at end</th></tr></thead><tbody>{data.policies.find((r:Data)=>r.policy===tracePolicy).timeline.map((p:Data)=><tr key={p.minute_end}><td>{p.minute_end} min</td><th>{p.stage.replaceAll('_',' ')}</th><td>{p.request_kw==null?'—':`${number(p.request_kw,2)} kW`}</td><td>{p.delivered_kw==null?'—':`${number(p.delivered_kw,2)} kW`}</td><td>{p.gap_kw==null?'—':`${number(p.gap_kw,2)} kW`}</td><td>{p.charging_kw==null?'—':`${number(p.charging_kw,2)} kW`}</td><td>{p.network_kw==null?'—':`${number(p.network_kw,2)} kW`}</td><td>{number(p.debt_kwh,2)} kWh</td></tr>)}</tbody></table></div></details><button onClick={()=>download(data,'two-event-comparison.json')}>Download scenario results</button></>}
 <p>Each shortage lasts one hour. The naive policy lacks a reserve guard; the reserve-aware policy uses a 7-point charge margin. The assumed extra shortage represents a possible cloud or forecast error, not measured solar. Unmet reduction is not household unserved energy. The optional simulated gateway failure releases affected selected homes after 30 minutes, with no replacements; failed homes remain unavailable for the second event. Recharge remains idealized and independent of the gateway. A one-hour recovery deadline is assumed for first-event participants. If the second event starts sooner, the model assumes no charging during it; first-event debt still outstanding at its start misses the deadline. This comparison does not model phases, actual inverter control, household outage backup or later recharge.</p></section>;
}


function EvidenceMatrix(){
 const [data,setData]=useState<Data|null>(null);const [busy,setBusy]=useState(false);const [error,setError]=useState('');const [scenario,setScenario]=useState('reference');
 async function run(){setBusy(true);setError('');try{setData(await api('/evidence/two-event-matrix'));}catch(e){setError((e as Error).message);}finally{setBusy(false);}}
 return <section id="scenario-matrix" tabIndex={-1} className="panel block"><h2>Two-event scenario matrix [SIM]</h2><p>Five matched seeds per scenario compare no intervention, naive dispatch with immediate recharge, and reserve-aware dispatch with feeder-aware recharge. Each policy receives the same synthetic homes and starting battery charge within a run.</p><button disabled={busy} onClick={run}>{busy?'Running scenarios…':'Run scenario matrix'}</button>{error && <p role="alert">{error}</p>}
 {data && <><label>Scenario to inspect<select value={scenario} onChange={e=>setScenario(e.target.value)}><option value="all">All scenarios</option>{Object.keys(data.scenario_parameters).map(name=><option key={name} value={name}>{name.replaceAll('_',' ')}</option>)}</select></label><div className="table-wrap"><table><thead><tr><th>Scenario</th><th>Policy</th><th>Median minimum relief</th><th>10th percentile</th><th>Worst relief</th><th>First-event gap</th><th>Gateway releases</th><th>Second-event gap</th><th>Second-hour household energy unserved</th><th>Failed to cover</th><th>Mean reserve violations</th><th>1h deadline misses</th><th>Turn Gini</th><th>Shortfall time</th><th>Debt after second</th></tr></thead><tbody>{data.summaries.filter((r:Data)=>scenario==='all' || r.scenario===scenario).map((r:Data)=><tr key={`${r.scenario}-${r.policy}`}><th>{r.scenario.replaceAll('_',' ')}</th><td>{r.policy}</td><td>{number(r.median_second_min_kw,2)} kW</td><td>{number(r.p10_second_min_kw,2)} kW</td><td>{number(r.worst_second_min_kw,2)} kW</td><td>{number(r.mean_first_gap_kwh,2)} kWh</td><td>{number(r.mean_mid_event_releases,1)}</td><td>{number(r.mean_second_gap_kwh,2)} kWh</td><td>{r.mean_second_unserved_kwh==null?'Not modelled':`${number(r.mean_second_unserved_kwh,2)} kWh · range ${number(r.min_second_unserved_kwh,2)}–${number(r.max_second_unserved_kwh,2)}`}</td><td>{r.failed_to_cover} / {r.runs}</td><td>{number(r.mean_reserve_violations,1)}</td><td>{r.mean_deadline_misses==null?'Not assessed':number(r.mean_deadline_misses,1)}</td><td>{number(r.mean_turn_gini,3)}</td><td>{number(r.mean_shortfall_minutes,0)} min</td><td>{number(r.mean_debt_kwh,2)} kWh</td></tr>)}</tbody></table></div><button onClick={()=>download(data,'two-event-matrix.json')}>Download seeds and results</button><p>Verify this file locally with <code>python -m scenarios.two_event two-event-matrix.json</code> using the matching source. This checks reproducibility, not authenticity or real-world validity.</p></>}
 <p>Relief is the minimum modelled 15-minute power during the second event. The 10th percentile interpolates across only five seeds and is not guaranteed firm capacity. Reduction-gap kWh is not household energy unserved. Phase scenarios assume one known phase per home and that chargers use the same phase; unknown mappings are excluded. Other scenarios are feeder-wide. In the gateway-loss scenario, a seeded 30% of gateways fail halfway through the first event. Selected affected homes release immediately, receive no replacements and remain unavailable for the second event. Recharge is idealized and does not depend on those gateways. The table reports averages across five runs. The unknown-battery case excludes unknown data from reserve-aware selection; naive selection ignores that flag. All first-event participants are assumed to have a one-hour recovery deadline. If the second shortage starts sooner, no charging occurs during it and first-event debt still outstanding at its start misses the deadline. Gini compares turns among enrolled, non-medical homes. Select an outage scenario to compare ordinary backup, naive dispatch and BrownIn. The model assumes insufficient relief trips the affected line for 15 minutes. Backed appliances can keep running until batteries reach the inverter cutoff. The range shows the lowest and highest of five synthetic runs. Other scenarios report reduction gaps only. Physical trips, real generation and real devices are unverified; no physical validation is implied.</p></section>;
}
