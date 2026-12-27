import { useEffect, useRef } from 'react';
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
  useEffect(() => {
    const target = host.current!;
    const controller = new AbortController();
    let frame = 0;
    const position = () => {
      const launcher = target.querySelector<HTMLElement>('.vdk-edge-launcher');
      if (!launcher) return;
      if (target.querySelector('.vdk-edge-open')) {
        launcher.style.top = '';
        launcher.style.visibility = '';
        return;
      }
      const controls = [...document.querySelectorAll<HTMLElement>('#root button, #root a, #root input, #root select, #root summary, .tour-card')]
        .filter(element => !target.contains(element))
        .map(element => element.getBoundingClientRect())
        .filter(rect => rect.width && rect.height);
      const size = launcher.offsetWidth;
      const gap = 16;
      const right = document.documentElement.clientWidth - size - gap;
      const bottom = window.innerHeight - size - gap;
      const available = [bottom, bottom - size - gap, gap].find(top =>
        top >= gap && controls.every(rect => rect.right <= right - 6 || rect.left >= right + size + 6 ||
          rect.bottom <= top - 6 || rect.top >= top + size + 6));
      launcher.style.visibility = available === undefined ? 'hidden' : '';
      launcher.style.top = available === undefined ? '' : available + 'px';
    };
    const schedule = () => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(position);
    };
    const observer = new MutationObserver(schedule);
    const root = document.getElementById('root')!;
    observer.observe(target, {subtree: true, attributes: true, attributeFilter: ["class"]});
    observer.observe(root, {childList: true, subtree: true, attributes: true, attributeFilter: ['class', 'open', 'style']});
    window.addEventListener('scroll', schedule, true);
    window.addEventListener('resize', schedule);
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
        chat = await runtime.mount({ ...webchat, mode: 'bubble', baseUrl, botId, target, autoFocus: false });
        if (controller.signal.aborted) chat.destroy();
        else {
          schedule();
        }
      }
    }
    mount().catch(() => {
      if (!controller.signal.aborted) target.replaceChildren();
    });
    return () => {
      controller.abort();
      observer.disconnect();
      cancelAnimationFrame(frame);
      window.removeEventListener('scroll', schedule, true);
      window.removeEventListener('resize', schedule);
      chat?.destroy();
    };
  }, []);
  return <div className="reviewer-chat" ref={host} />;
}
