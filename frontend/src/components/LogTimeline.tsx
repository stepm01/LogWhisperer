import { useEffect, useId, useState } from 'react'
import { getHistogram, MOCK_HISTOGRAM, type HistogramInterval, type HistogramQuery, type HistogramResponse } from '../api'
import { DEFAULT_CHART_SETTINGS, INTERVAL_LABELS, INTERVALS, type ChartSettings } from '../chartSettings'
import type { UnitKind } from '../levels'
import TimelineChart from './TimelineChart'
import type { TimelineRange } from '../timelineRange'

interface Result {
  key: string
  data?: HistogramResponse
  error?: string
}

/** Request lifecycle is independent of table pagination and never displays another query's results. */
function LogTimeline({ query, unavailable, range, onSelectRange, onClearRange, levels, unit, settings, onSettingsChange }: {
  query: HistogramQuery | null
  unavailable?: string
  range?: TimelineRange
  onSelectRange?: (range: TimelineRange) => void
  onClearRange?: () => void
  /** The levels this file has and what its scored units are called (#146). */
  levels?: string[]
  unit?: UnitKind
  settings?: ChartSettings
  onSettingsChange?: (settings: ChartSettings) => void
}) {
  const heading = useId()
  const [result, setResult] = useState<Result | null>(null)
  const [attempt, setAttempt] = useState(0)
  const [localSettings, setLocalSettings] = useState<ChartSettings>({ kind: 'line', interval: '' })
  const { kind, interval } = settings ?? localSettings
  const changeSettings = onSettingsChange ?? setLocalSettings
  const queryKey = JSON.stringify(query && interval ? { ...query, interval } : query)
  const key = `${queryKey}#${attempt}`

  useEffect(() => {
    const current = JSON.parse(queryKey) as HistogramQuery | null
    if (!current) return
    const controller = new AbortController()
    getHistogram(current, controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) setResult({ key, data })
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) {
          setResult({ key, error: error instanceof Error ? error.message : 'Could not load timeline.' })
        }
      })
    return () => controller.abort()
  }, [queryKey, key])

  const current = result?.key === key ? result : null
  const data = query ? current?.data : undefined
  return (
    <section className="timeline" aria-labelledby={heading}>
      <div className="timeline-head">
        <h2 id={heading}>Activity over time</h2>
        {data && <span className="count">Per {INTERVAL_LABELS[data.interval]} · UTC</span>}
        {MOCK_HISTOGRAM && <span className="tag">Sample timeline data</span>}
        {(range?.start || range?.end) && onClearRange && <button type="button" onClick={onClearRange}>Clear range</button>}
        <div className="timeline-controls">
          <label className="page-size">
            Bucket size
            <select value={interval} onChange={(event) => changeSettings({ kind, interval: event.target.value as HistogramInterval | '' })}>
              <option value="">Auto</option>
              {INTERVALS.map((value) => <option key={value} value={value}>{INTERVAL_LABELS[value]}</option>)}
            </select>
          </label>
          <label className="page-size">
            Chart
            <select value={kind} onChange={(event) => changeSettings({ kind: event.target.value as ChartSettings['kind'], interval })}>
              <option value="line">Lines</option>
              <option value="bar">Bars</option>
            </select>
          </label>
          {onSettingsChange && <button type="button" onClick={() => changeSettings(DEFAULT_CHART_SETTINGS)}>Reset chart</button>}
        </div>
      </div>
      {(range?.start || range?.end) && <p className="timeline-note" role="status">Selected range: {range.start ? range.start.replace('T', ' ') : 'Beginning of file'} – {range.end ? range.end.replace('T', ' ') : 'End of file'} UTC.</p>}
      {MOCK_HISTOGRAM && <p className="timeline-note">Fixed sample counts, independent of this file and its filters.</p>}
      {!query ? <p role="status" className="timeline-note">{unavailable}</p> : current?.error ? (
        <div className="alert alert-box" role="alert">
          <span>{current.error}</span>
          <button type="button" onClick={() => setAttempt((value) => value + 1)}>Retry timeline</button>
        </div>
      ) : !data ? <p role="status" className="placeholder">Loading timeline…</p> : data.buckets.length === 0 ? (
        <p className="timeline-note">No timestamped lines match these filters.</p>
      ) : (
        <>
          <TimelineChart key={key} data={data} range={range} onSelectRange={onSelectRange} kind={kind} levels={levels} unit={unit} />
          {data.buckets.some((bucket) => bucket.flagged !== undefined) && (
            <p className="timeline-note">Flagged blocks are counted across this file within the time range; search, level and block filters apply only to line counts. Blocks without timestamps are omitted.</p>
          )}
        </>
      )}
    </section>
  )
}

export default LogTimeline
