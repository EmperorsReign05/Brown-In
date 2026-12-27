type Health = { ok: boolean; isolated_demo: boolean };

let startup: Promise<Health> | undefined;

// Share one public readiness check across the landing page and demo entry points.
export function wakeApi(base: string) {
  if (!startup) {
    startup = checkHealth(base).finally(() => { startup = undefined; });
  }
  return startup;
}

async function checkHealth(base: string): Promise<Health> {
  const signal = AbortSignal.timeout(75000);
  for (let attempt = 0; attempt < 4; attempt++) {
    if (attempt) await new Promise(resolve => setTimeout(resolve, 1500 * attempt));
    let response: Response;
    try {
      response = await fetch(base + '/healthz', { cache: 'no-store', signal });
    } catch {
      if (signal.aborted) break;
      continue;
    }
    if ([502, 503, 504].includes(response.status)) continue;
    if (!response.ok) break;
    const health = await response.json();
    if (health.ok === true) return health;
  }
  throw new Error('The simulation server is taking longer than expected. Try again shortly.');
}
