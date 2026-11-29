import { useEffect, useState } from 'react'
import { formatReportDate, formatScore } from '../accuracy'
import { ApiError, getAccuracy, type AccuracyReport } from '../api'

type Load =
  | { state: 'loading' }
  | { state: 'missing' }
  | { state: 'error'; message: string }
  | { state: 'ready'; report: AccuracyReport }

const ANSWER_TYPES: Record<string, string> = { count: 'Counts', list: 'Lists', time: 'Times', yes_no: 'Yes / no' }

function decimals(value: number): string {
  return Number.isFinite(value) ? value.toFixed(3) : '—'
}

/** The latest accuracy report: question answering and anomaly detection (US-6-T-6). */
function AccuracyPage() {
  const [load, setLoad] = useState<Load>({ state: 'loading' })
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    getAccuracy(controller.signal).then(
      (report) => setLoad({ state: 'ready', report }),
      (error: unknown) => {
        if (controller.signal.aborted) return
        if (error instanceof ApiError && error.status === 404) setLoad({ state: 'missing' })
        else setLoad({ state: 'error', message: error instanceof Error ? error.message : 'Could not load the accuracy report.' })
      },
    )
    return () => controller.abort()
  }, [attempt])

  return (
    <>
      <h1>Accuracy</h1>
      <p className="lead">How often the question box answers correctly, and how well the anomaly detector finds problems, on our evaluation data.</p>

      {load.state === 'loading' && <p className="placeholder" role="status">Loading accuracy…</p>}

      {load.state === 'missing' && (
        <div className="placeholder" role="status">
          <p className="accuracy-empty">No accuracy report yet.</p>
          <p className="accuracy-empty">Run <code>python -m eval.report</code> to create one.</p>
        </div>
      )}

      {load.state === 'error' && (
        <div className="alert alert-box" role="alert">
          <span>{load.message}</span>
          <button type="button" onClick={() => { setLoad({ state: 'loading' }); setAttempt((n) => n + 1) }}>Try again</button>
        </div>
      )}

      {load.state === 'ready' && <Report report={load.report} />}
    </>
  )
}

function Report({ report }: { report: AccuracyReport }) {
  const { questions, detector } = report
  const types = Object.entries(questions.by_answer_type ?? {})
  const splits = Object.entries(detector.splits ?? {})

  return (
    <>
      <p className="accuracy-date">Report from {formatReportDate(report.generated_at)}</p>

      <section className="accuracy-section" aria-labelledby="accuracy-questions">
        <h2 id="accuracy-questions">Question answering</h2>
        <p className="accuracy-hint">Share of evaluation questions answered correctly, checked against verified answers.</p>
        <dl className="summary">
          <div><dt>Accuracy</dt><dd>{formatScore(questions)}</dd></div>
          <div><dt>Model</dt><dd className="accuracy-name"><code>{questions.model}</code></dd></div>
          <div><dt>Question set</dt><dd className="accuracy-name"><code>{questions.set}</code></dd></div>
        </dl>
        {types.length > 0 && (
          <div className="table-wrap">
            <table className="accuracy-table">
              <caption className="visually-hidden">Accuracy by answer type</caption>
              <thead>
                <tr><th scope="col">Answer type</th><th scope="col">Correct</th><th scope="col">Accuracy</th></tr>
              </thead>
              <tbody>
                {types.map(([type, score]) => (
                  <tr key={type}>
                    <th scope="row">{ANSWER_TYPES[type] ?? type}</th>
                    <td>{score.correct} of {score.total}</td>
                    <td>{score.total ? `${(score.correct / score.total * 100).toFixed(1)}%` : '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="accuracy-section" aria-labelledby="accuracy-detector">
        <h2 id="accuracy-detector">Anomaly detector</h2>
        <p className="accuracy-hint">Precision: how often a flagged block is a real problem. Recall: how many real problems are flagged. F1 balances missed anomalies against false alarms (1.000 is perfect).</p>
        <dl className="summary">
          <div><dt>Model</dt><dd className="accuracy-name"><code>{detector.model}</code></dd></div>
        </dl>
        {splits.length > 0 && (
          <div className="table-wrap">
            <table className="accuracy-table">
              <caption className="visually-hidden">Detector scores by test split</caption>
              <thead>
                <tr><th scope="col">Test split</th><th scope="col">Precision</th><th scope="col">Recall</th><th scope="col">F1</th></tr>
              </thead>
              <tbody>
                {splits.map(([split, score]) => (
                  <tr key={split}>
                    <th scope="row"><code>{split}</code></th>
                    <td>{decimals(score.precision)}</td>
                    <td>{decimals(score.recall)}</td>
                    <td>{decimals(score.f1)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </>
  )
}

export default AccuracyPage
