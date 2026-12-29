import { useEffect, useRef, useState } from 'react';
import { Icon } from './Icon';
import './ReviewerChat.css';

const baseUrl = 'https://vdk-viber-runtime-prod.bot.botpress.host';
const botId = 'ed07b089-d905-4167-857a-46d6573fc797';

type Webchat = {
  mount: (options: Record<string, unknown>) => Promise<{ destroy: () => void }>;
};

let assets: Promise<Webchat> | undefined;
function loadWebchat() {
  if (assets) return assets;
  assets = new Promise<Webchat>((resolve, reject) => {
    const stylesheet = document.createElement('link');
    stylesheet.rel = 'stylesheet';
    stylesheet.href = baseUrl + '/edge/webchat.css';
    const script = document.createElement('script');
    script.src = baseUrl + '/edge/webchat.js';
    const failed = () => {
      stylesheet.remove();
      script.remove();
      assets = undefined;
      reject(new Error('Chat unavailable'));
    };
    stylesheet.onerror = script.onerror = failed;
    script.onload = () => {
      const runtime = (window as Window & { VdkEdgeWebchat?: Webchat }).VdkEdgeWebchat;
      if (runtime) resolve(runtime);
      else failed();
    };
    document.head.append(stylesheet, script);
  });
  return assets;
}

export function ReviewerChat() {
  const host = useRef<HTMLDivElement>(null);
  const [dismissed, setDismissed] = useState(false);
  useEffect(() => {
    function hideAfterScroll() {
      if (window.scrollY > 100) setDismissed(true);
    }
    hideAfterScroll();
    window.addEventListener('scroll', hideAfterScroll, { passive: true });
    return () => window.removeEventListener('scroll', hideAfterScroll);
  }, []);
  useEffect(() => {
    const target = host.current!;
    const controller = new AbortController();
    let chat: Awaited<ReturnType<Webchat['mount']>> | undefined;
    async function mount() {
      const runtime = await loadWebchat();
      if (controller.signal.aborted) return;
      const response = await fetch(`${baseUrl}/edge/bots/${botId}/config`, {
        signal: AbortSignal.any([controller.signal, AbortSignal.timeout(10000)]),
      });
      if (!response.ok) throw new Error('Chat configuration unavailable');
      const { webchat } = await response.json();
      if (!controller.signal.aborted) {
        chat = await runtime.mount({
          ...webchat, mode: 'bubble', position: 'right', theme: 'light',
          avatarUrl: new URL('/favicon.svg', window.location.origin).href,
          baseUrl, botId, target, autoFocus: false,
        });
        if (controller.signal.aborted) chat.destroy();
      }
    }
    mount().catch(() => {
      if (!controller.signal.aborted) target.replaceChildren();
    });
    return () => {
      controller.abort();
      chat?.destroy();
    };
  }, []);
  return <div className="reviewer-chat">
    <div ref={host} onClickCapture={event => {
      if ((event.target as Element).closest('.vdk-edge-launcher')) setDismissed(true);
    }} />
    {!dismissed && <div className="chat-invitation">
      <button onClick={() => host.current?.querySelector<HTMLButtonElement>('.vdk-edge-launcher')?.click()}>
        Questions? Ask BrownIn Assistant
      </button>
      <button aria-label="Dismiss chat invitation" onClick={() => setDismissed(true)}><Icon name="close" /></button>
    </div>}
  </div>;
}
