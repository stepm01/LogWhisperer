/**
 * A tiny path router: enough for a couple of pages without adding a dependency.
 * Routes: `/` (upload) and `/logs/<file_id>` (log table).
 */

import { useSyncExternalStore } from 'react'

function subscribe(onChange: () => void): () => void {
  window.addEventListener('popstate', onChange)
  return () => window.removeEventListener('popstate', onChange)
}

/** The current URL path; re-renders when it changes. */
export function usePath(): string {
  return useSyncExternalStore(subscribe, () => window.location.pathname)
}

/** Goes to `path`, optionally carrying data for the next page in history state. */
export function navigate(path: string, state: unknown = null): void {
  window.history.pushState(state, '', path)
  window.dispatchEvent(new PopStateEvent('popstate', { state }))
}

export function logsPath(fileId: string): string {
  return `/logs/${encodeURIComponent(fileId)}`
}

/** Returns the file_id from a `/logs/<file_id>` path, or null. */
export function matchLogsPath(path: string): string | null {
  const match = /^\/logs\/([^/]+)\/?$/.exec(path)
  return match ? decodeURIComponent(match[1]) : null
}
