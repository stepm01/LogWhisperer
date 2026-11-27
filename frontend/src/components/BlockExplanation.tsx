import { useEffect, useRef, useState } from 'react'
import { ApiError, getBlockSummary, type BlockSummary } from '../api'

interface BlockExplanationProps {
  fileId: string
  blockId: string
  onRevealLine: (lineNo: number) => void
}

type ExplanationState =
  | { status: 'idle' | 'loading' }
  | { status: 'error'; message: string }
  | { status: 'ready'; summary: BlockSummary }

export default function BlockExplanation({ fileId, blockId, onRevealLine }: BlockExplanationProps) {
  const [state, setState] = useState<ExplanationState>({ status: 'idle' })
  const pending = useRef<AbortController | null>(null)

  useEffect(() => () => pending.current?.abort(), [])

  async function explain() {
    if (pending.current) return
    const controller = new AbortController()
    pending.current = controller
    setState({ status: 'loading' })
    try {
      const summary = await getBlockSummary(fileId, blockId, controller.signal)
      if (!controller.signal.aborted) setState({ status: 'ready', summary })
    } catch (error) {
      if (controller.signal.aborted) return
      const message = error instanceof ApiError && error.status === 502
        ? 'The language model is unavailable.'
        : 'Could not explain this block.'
      setState({ status: 'error', message })
    } finally {
      pending.current = null
    }
  }

  return (
    <>
      {state.status !== 'ready' && (
        <button
          type="button"
          className="link-button"
          aria-label={`Explain ${blockId}`}
          disabled={state.status === 'loading'}
          onClick={explain}
        >
          Explain
        </button>
      )}
      {state.status === 'loading' && <p role="status">Loading explanation…</p>}
      {state.status === 'error' && <p role="alert">{state.message}</p>}
      {state.status === 'ready' && (
        <div aria-live="polite">
          {state.summary.status === 'insufficient_evidence'
            ? <p>Not enough evidence to explain this block</p>
            : state.summary.sentences.map(({ text, line_nos }, index) => (
              <p key={index}>
                {text}
                {line_nos.map((lineNo) => (
                  <span key={lineNo}>
                    {' '}
                    <button type="button" className="link-button" onClick={() => onRevealLine(lineNo)}>
                      Line {lineNo}
                    </button>
                  </span>
                ))}
              </p>
            ))}
        </div>
      )}
    </>
  )
}
