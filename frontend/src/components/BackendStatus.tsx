import { useCallback, useEffect, useState } from 'react'
import { API_URL, getHealth } from '../api'

type Health = { state: 'checking' } | { state: 'ok' } | { state: 'error'; message: string }

/** Small indicator showing whether GET /api/health answers. Click to check again. */
function BackendStatus() {
  const [health, setHealth] = useState<Health>({ state: 'checking' })

  const load = useCallback((signal?: AbortSignal) => {
    getHealth(signal)
      .then(() => setHealth({ state: 'ok' }))
      .catch((error: unknown) => {
        if (signal?.aborted) return
        const message = error instanceof Error ? error.message : 'Unknown error.'
        setHealth({ state: 'error', message })
      })
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    load(controller.signal)
    return () => controller.abort()
  }, [load])

  function check() {
    setHealth({ state: 'checking' })
    load()
  }

  const label = {
    checking: 'Checking backend…',
    ok: 'Backend connected',
    error: 'Backend not reachable',
  }[health.state]

  const title =
    health.state === 'error'
      ? `${health.message} Click to check again.`
      : `${API_URL}. Click to check again.`

  return (
    <button
      type="button"
      className={`backend-status status status-${health.state}`}
      onClick={check}
      disabled={health.state === 'checking'}
      title={title}
      aria-live="polite"
    >
      {label}
    </button>
  )
}

export default BackendStatus
