import { ref } from 'vue'

/**
 * SPA upgrade trigger (issue #15).
 *
 * deploy.sh bakes the deployed commit id into this bundle (VITE_BUILD_ID)
 * while the backend stamps the same id on every API response
 * (X-App-Version) and exposes it at GET /api/version/. When the two
 * diverge, this tab is running an outdated build and the user is asked to
 * refresh — a new backend can otherwise break an old client.
 */

/** Build id baked in at deploy time; "dev" in dev builds (checks off). */
const bakedBuildId: string = import.meta.env.VITE_BUILD_ID ?? 'dev'

/** True once the server is known to run a different build than this tab. */
export const appOutdated = ref(false)

/** Pure comparison used by checkServerBuildId. */
export function isOutdated(baked: string, server: string): boolean {
  if (!baked || !server || baked === 'dev' || server === 'dev')
    return false
  return baked !== server
}

/** Feed a server-reported build id (response header or /api/version/). */
export function checkServerBuildId(serverBuildId?: string | null): void {
  if (isOutdated(bakedBuildId, serverBuildId ?? ''))
    appOutdated.value = true
}

const POLL_INTERVAL_MS = 5 * 60 * 1000

/**
 * Poll /api/version/ so a tab with no API traffic (e.g. parked on a
 * half-filled form) still learns about a new deploy. Plain fetch on
 * purpose: no SDK dependency, no trip through the response interceptor.
 */
export function startVersionPolling(): void {
  if (bakedBuildId === 'dev')
    return

  async function poll() {
    if (document.hidden || appOutdated.value)
      return
    try {
      const res = await fetch('/api/version/', { credentials: 'include' })
      if (!res.ok)
        return
      const data = await res.json()
      checkServerBuildId(data.build_id)
    }
    catch {
      // Offline or server mid-restart — try again on the next tick.
    }
  }

  window.setInterval(() => {
    void poll()
  }, POLL_INTERVAL_MS)
}
