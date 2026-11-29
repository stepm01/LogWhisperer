/**
 * A tiny path router: enough for a couple of pages without adding a dependency.
 * Routes: `/` (upload), `/logs/<file_id>` (log table) and `/accuracy` (accuracy report).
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

/** The current query string (e.g. `?page=2`); re-renders when it changes. */
export function useSearch(): string {
  return useSyncExternalStore(subscribe, () => window.location.search)
}

/** Goes to `path`, optionally carrying data for the next page in history state. */
export function navigate(path: string, state: unknown = null): void {
  window.history.pushState(state, '', path)
  window.dispatchEvent(new PopStateEvent('popstate', { state }))
}

/**
 * Replaces the query string without adding a history entry, so the back button
 * still leaves the page. Keeps the current history state.
 */
export function replaceSearch(params: URLSearchParams): void {
  const search = params.toString()
  const url = `${window.location.pathname}${search ? `?${search}` : ''}`
  window.history.replaceState(window.history.state, '', url)
  window.dispatchEvent(new PopStateEvent('popstate', { state: window.history.state }))
}

export function logsPath(fileId: string): string {
  return `/logs/${encodeURIComponent(fileId)}`
}

/** Returns the file_id from a `/logs/<file_id>` path, or null. */
export function matchLogsPath(path: string): string | null {
  const match = /^\/logs\/([^/]+)\/?$/.exec(path)
  return match ? decodeURIComponent(match[1]) : null
}

export function accuracyPath(): string {
  return '/accuracy'
}

/** True for the `/accuracy` page (a trailing slash is allowed). */
export function matchAccuracyPath(path: string): boolean {
  return /^\/accuracy\/?$/.test(path)
}
