import { useCallback, useEffect, useState } from 'react'
import { API_URL, getHealth } from './api'

type Health =
  | { state: 'checking' }
  | { state: 'ok'; checkedAt: Date }
  | { state: 'error'; message: string; checkedAt: Date }

function App() {
  const [health, setHealth] = useState<Health>({ state: 'checking' })

  const load = useCallback((signal?: AbortSignal) => {
    getHealth(signal)
      .then(() => setHealth({ state: 'ok', checkedAt: new Date() }))
      .catch((error: unknown) => {
        if (signal?.aborted) return
        const message = error instanceof Error ? error.message : 'Unknown error.'
        setHealth({ state: 'error', message, checkedAt: new Date() })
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

  return (
    <>
      <header className="topbar">
        <div className="container topbar-inner">
          <a className="wordmark" href="/">
            LogWhisperer
          </a>
        </div>
      </header>

      <main className="container page">
        <h1>Ask your logs what went wrong.</h1>
        <p className="lead">
          Upload a system log, browse and filter it, and find the lines that matter.
        </p>

        <section className="panel" aria-labelledby="status-heading">
          <div className="panel-head">
            <h2 id="status-heading">System status</h2>
            <button
              type="button"
              onClick={check}
              disabled={health.state === 'checking'}
            >
              Check again
            </button>
          </div>

          <dl className="rows" aria-live="polite">
            <div className="row">
              <dt>Backend</dt>
              <dd>
                <StatusText health={health} />
              </dd>
            </div>
            <div className="row">
              <dt>Address</dt>
              <dd className="mono">{API_URL}</dd>
            </div>
            {health.state !== 'checking' && (
              <div className="row">
                <dt>Last checked</dt>
                <dd>{health.checkedAt.toLocaleTimeString()}</dd>
              </div>
            )}
          </dl>

          {health.state === 'error' && (
            <p className="hint">
              {health.message} Make sure the backend is running on that address, or set{' '}
              <code>VITE_API_URL</code> in <code>frontend/.env</code>.
            </p>
          )}
        </section>
      </main>
    </>
  )
}

function StatusText({ health }: { health: Health }) {
  switch (health.state) {
    case 'checking':
      return <span className="status">Checking…</span>
    case 'ok':
      return <span className="status status-ok">Connected</span>
    case 'error':
      return <span className="status status-error">Not reachable</span>
  }
}

export default App
