import { useEffect, type RefObject } from 'react';

// Touch only an existing private session while its walkthrough is visible.
export function useDemoHeartbeat(apiBase: string, session: RefObject<string>) {
  useEffect(() => {
    const controller = new AbortController();
    let pending = false;
    async function keepAlive() {
      if (pending || !session.current || document.visibilityState !== 'visible') return;
      pending = true;
      try {
        await fetch(apiBase + '/healthz', {
          cache: 'no-store',
          headers: { 'X-BrownIn-Session': session.current },
          signal: AbortSignal.any([controller.signal, AbortSignal.timeout(15000)]),
        });
      } catch {
        // A transient failure can recover on the next heartbeat or user action.
      } finally {
        pending = false;
      }
    }
    const timer = window.setInterval(keepAlive, 60000);
    document.addEventListener('visibilitychange', keepAlive);
    return () => {
      controller.abort();
      window.clearInterval(timer);
      document.removeEventListener('visibilitychange', keepAlive);
    };
  }, [apiBase, session]);
}
