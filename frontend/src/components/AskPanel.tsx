import { useEffect, useId, useRef, useState, type FormEvent } from 'react'
import { ApiError, askQuestion, type AskModel, type AskResponse, type LogLine } from '../api'

const MODEL_STORAGE_KEY = 'logwhisperer.askModel'

function readModel(): AskModel {
  try {
    return sessionStorage.getItem(MODEL_STORAGE_KEY) === 'ours' ? 'ours' : 'api'
  } catch {
    return 'api'
  }
}

interface AskPanelProps {
  fileId: string
  onRevealLine: (lineNo: number) => void
}

function formatTimestamp(timestamp: string | null): string {
  return timestamp ? timestamp.replace('T', ' ').slice(0, 19) : 'No timestamp'
}

function EvidenceLine({ line, onReveal }: { line: LogLine; onReveal: () => void }) {
  return (
    <li className="ask-evidence-item">
      <button type="button" className="link-button ask-line-link" onClick={onReveal}>
        Line {line.line_no.toLocaleString()}
      </button>
      <span className="ask-evidence-meta">
        {formatTimestamp(line.timestamp)} · {line.level ?? 'Unparsed'} · {line.component ?? 'No component'}
      </span>
      <p>{line.message ?? line.raw}</p>
    </li>
  )
}

/** Ask one question about the current file and show the answer with its evidence. */
function AskPanel({ fileId, onRevealLine }: AskPanelProps) {
  const headingId = useId()
  const inputId = useId()
  const modelId = useId()
  const modelSelectionEnabled =
    import.meta.env.VITE_MOCK_ASK === 'true' || import.meta.env.VITE_ASK_MODEL_SELECTION === 'true'
  const [model, setModel] = useState(readModel)
  const controllerRef = useRef<AbortController | null>(null)
  const [question, setQuestion] = useState('')
  const [response, setResponse] = useState<AskResponse | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [offerApi, setOfferApi] = useState(false)
  const [blank, setBlank] = useState(false)
  const [loading, setLoading] = useState(false)

  useEffect(() => () => controllerRef.current?.abort(), [])

  function changeModel(next: AskModel) {
    if (next === model) return
    controllerRef.current?.abort()
    controllerRef.current = null
    setLoading(false)
    setError(null)
    setOfferApi(false)
    setModel(next)
    try {
      sessionStorage.setItem(MODEL_STORAGE_KEY, next)
    } catch {
      // The selector still works for this panel when storage is unavailable.
    }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const trimmed = question.trim()
    if (!trimmed) {
      setBlank(true)
      return
    }

    controllerRef.current?.abort()
    const controller = new AbortController()
    controllerRef.current = controller
    setBlank(false)
    setError(null)
    setOfferApi(false)
    setResponse(null)
    setLoading(true)

    try {
      const next = modelSelectionEnabled
        ? await askQuestion(fileId, trimmed, controller.signal, model)
        : await askQuestion(fileId, trimmed, controller.signal)
      if (!controller.signal.aborted) setResponse(next)
    } catch (caught: unknown) {
      if (controller.signal.aborted) return
      if (modelSelectionEnabled && model === 'ours' && caught instanceof ApiError && caught.status === 502) {
        setError('Could not complete the request with our model. Switch to the API model and try again.')
        setOfferApi(true)
      } else {
        setError(caught instanceof Error ? caught.message : 'Could not answer the question.')
      }
    } finally {
      if (controllerRef.current === controller) {
        controllerRef.current = null
        setLoading(false)
      }
    }
  }

  return (
    <section className="ask" aria-labelledby={headingId}>
      <div className="ask-head">
        <h2 id={headingId}>Ask about these logs</h2>
        <p>Answers include the log lines used as evidence.</p>
      </div>

      <form className="ask-form" onSubmit={submit} aria-busy={loading} noValidate>
        {modelSelectionEnabled && (
          <>
            <label htmlFor={modelId}>Query model</label>
            <select
              id={modelId}
              value={model}
              onChange={(event) => changeModel(event.target.value === 'ours' ? 'ours' : 'api')}
            >
              <option value="api">API model</option>
              <option value="ours">Our fine-tuned model</option>
            </select>
          </>
        )}
        <label htmlFor={inputId}>Question</label>
        <div className="ask-controls">
          <input
            id={inputId}
            type="text"
            value={question}
            aria-invalid={blank || undefined}
            aria-describedby={blank ? `${inputId}-error` : undefined}
            placeholder="For example: What happened at the start of this file?"
            onChange={(event) => {
              setQuestion(event.target.value)
              if (event.target.value.trim()) setBlank(false)
            }}
          />
          <button type="submit" className="button-primary" disabled={loading}>
            {loading ? 'Answering…' : 'Ask'}
          </button>
        </div>
        {blank && (
          <p id={`${inputId}-error`} className="field-error" role="alert">
            Enter a question.
          </p>
        )}
      </form>

      {loading && (
        <p className="ask-status" role="status">
          Looking for an answer…
        </p>
      )}

      {error && (
        <div className="alert ask-alert">
          <div role="alert">{error}</div>
          {offerApi && (
            <button type="button" className="link-button" onClick={() => {
              changeModel('api')
              document.getElementById(inputId)?.focus()
            }}>
              Switch to API model
            </button>
          )}
        </div>
      )}

      {response && (
        <div className="ask-answer" aria-live="polite">
          <div className="ask-answer-head">
            <h3>Answer</h3>
            {response.model && <span className="count">Model: {response.model}</span>}
          </div>
          <p className="ask-answer-text">{response.answer}</p>

          {response.lines.length > 0 && (
            <div className="ask-evidence">
              <h4>Supporting log lines</h4>
              <ol>
                {response.lines.map((line) => (
                  <EvidenceLine key={line.line_no} line={line} onReveal={() => onRevealLine(line.line_no)} />
                ))}
              </ol>
            </div>
          )}

          {response.query !== null && (
            <details className="ask-query">
              <summary>Show query</summary>
              <pre>{JSON.stringify(response.query, null, 2)}</pre>
            </details>
          )}
        </div>
      )}
    </section>
  )
}

export default AskPanel
