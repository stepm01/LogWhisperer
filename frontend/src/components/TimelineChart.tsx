import { useEffect, useId, useRef, useState } from 'react'
import type { HistogramBucket, HistogramResponse } from '../api'
import { chartSeries, levelsInFile, unitNoun, type Series, type UnitKind } from '../levels'
import { overlappingBuckets, rangeForBuckets, utcTime, type TimelineRange } from '../timelineRange'
import { useTimelineSelection } from './useTimelineSelection'
import TimelineBars from './TimelineBars'

const HEIGHT = 260
const LEFT = 52
const TOP = 48
const BOTTOM = HEIGHT - 44
// The flagged-blocks strip (US-9-T-2): one cell per bucket above the plot.
const STRIP_Y = 26
const STRIP_HEIGHT = 12


/** The API's zone-less timestamps are UTC, not the browser's local time. */
function utcDate(value: string): Date {
  return new Date(utcTime(value))
}

function utcLabel(value: string): string {
  return utcDate(value).toISOString().slice(0, 19).replace('T', ' ') + ' UTC'
}

function bucketDetails(bucket: HistogramBucket, series: Series[], unit: UnitKind): string {
  const noun = unitNoun(unit)
  const flagged = bucket.flagged === undefined
    ? `flagged ${noun}s unavailable`
    : `${bucket.flagged} flagged ${bucket.flagged === 1 ? noun : `${noun}s`}`
  const counts = series
    .map((one) => `${one.label} ${one.key === 'total' ? bucket.total : (bucket.levels[one.key] ?? 0)}`)
    .join(' · ')
  return `${utcLabel(bucket.start)} · ${counts} · ${flagged}`
}

/** Presentational SVG: positions and counts come exclusively from histogram buckets. */
function TimelineChart({ data, range, onSelectRange, kind = 'line', levels = [], unit = 'unknown' }: {
  data: HistogramResponse
  range?: TimelineRange
  onSelectRange?: (range: TimelineRange) => void
  /** Lines (default) or bars (US-9-T-2); both use the same scales. */
  kind?: 'line' | 'bar'
  /** The levels this file has (#146); empty keeps the HDFS pair. */
  levels?: string[]
  unit?: UnitKind
}) {
  // The levels these buckets actually contain, so a file with SEVERE but no
  // FAILURE charts SEVERE. `levels` is only the fallback for empty buckets.
  const present = levelsInFile(data)
  const series = chartSeries(present.length ? present : levels.length ? levels : ['INFO', 'WARN', 'ERROR'])
  const noun = unitNoun(unit)
  const id = useId()
  const chart = useRef<SVGSVGElement>(null)
  const [width, setWidth] = useState(800)
  const [focused, setFocused] = useState<string | null>(null)
  const [hovered, setHovered] = useState<string | null>(null)
  const buckets = data.buckets
  const selection = useTimelineSelection(buckets.length, width, onSelectRange ? (anchor, cursor) => {
    const next = rangeForBuckets(data, anchor, cursor)
    if (next) onSelectRange(next)
  } : undefined)
  useEffect(() => {
    if (!chart.current || typeof ResizeObserver === 'undefined') return
    const observer = new ResizeObserver(([entry]) => {
      if (entry.contentRect.width > 0) setWidth(Math.max(240, entry.contentRect.width))
    })
    observer.observe(chart.current)
    return () => observer.disconnect()
  }, [buckets.length])
  if (buckets.length === 0) return null

  const right = width - 24

  const first = utcDate(buckets[0].start).getTime()
  const last = utcDate(buckets[buckets.length - 1].start).getTime()
  const x = (bucket: HistogramBucket) => first === last
    ? (LEFT + right) / 2
    : LEFT + (utcDate(bucket.start).getTime() - first) / (last - first) * (right - LEFT)
  const maximum = Math.max(1, ...buckets.map((bucket) => bucket.total))
  const y = (value: number) => BOTTOM - value / maximum * (BOTTOM - TOP)
  const selected = buckets.find((bucket) => bucket.start === (hovered ?? focused ?? (selection.cursor !== null ? buckets[selection.cursor]?.start : null)))
  const indices = [...new Set(width < 520 ? [0, buckets.length - 1] : [0, Math.floor((buckets.length - 1) / 2), buckets.length - 1])]
  const missingFlags = buckets.some((bucket) => bucket.flagged === undefined)
  const highlighted = selection.preview ?? overlappingBuckets(data, range)
  const low = highlighted ? Math.min(...highlighted) : 0
  const high = highlighted ? Math.max(...highlighted) : 0
  const bandLeft = low === 0 ? LEFT : (x(buckets[low - 1]) + x(buckets[low])) / 2
  const bandRight = high === buckets.length - 1 ? right : (x(buckets[high]) + x(buckets[high + 1])) / 2
  const previewRange = selection.preview ? rangeForBuckets(data, ...selection.preview) : null
  const slot = (right - LEFT) / Math.max(1, buckets.length)
  const cell = Math.max(2, Math.min(slot * 0.9, 24))
  const cellLeft = (bucket: HistogramBucket) => Math.min(Math.max(x(bucket), LEFT + cell / 2), right - cell / 2) - cell / 2
  const mostFlagged = Math.max(1, ...buckets.map((bucket) => bucket.flagged ?? 0))
  // US-5-T-3 AC2's numbered diamonds whenever each bucket has room for its
  // diamond and count; only crowded charts fall back to the strip (US-9-T-2).
  const diamonds = slot >= 14 + 8 * String(mostFlagged).length
  const flagNoun = (count: number) => `flagged ${count === 1 ? noun : `${noun}s`}`

  return (
    <>
      <ul className="timeline-legend" aria-label="Timeline series">
        {series.map((one) => (
          <li key={one.key}>
            <svg width="28" height="12" aria-hidden="true">
              {kind === 'bar'
                ? <rect x="8" y="0" width="12" height="12" rx="2" className={`timeline-bars ${one.className}`} />
                : <line x1="0" x2="28" y1="6" y2="6" className={one.className} strokeWidth="2" strokeDasharray={one.dash} />}
            </svg>
            {one.label}
          </li>
        ))}
        {diamonds
          ? <li><span className="timeline-flag" aria-hidden="true">◆</span> Flagged {noun}s</li>
          : <li><span className="timeline-flag-swatch" aria-hidden="true" /> Flagged {noun}s (darker = more)</li>}
      </ul>
      {missingFlags && <p className="timeline-note">Anomaly markers unavailable — counts are missing for some time buckets.</p>}
      {onSelectRange && <p id={`${id}-instructions`} className="timeline-note">Drag across the plot to filter whole time buckets. Keyboard: Left/Right or Home/End to move, Enter or Space to start and apply a range, Escape to cancel.</p>}
      <svg ref={chart} className={`timeline-chart${onSelectRange ? ' timeline-selectable' : ''}`} viewBox={`0 0 ${width} ${HEIGHT}`} role="group" aria-labelledby={`${id}-title ${id}-description`} aria-describedby={onSelectRange ? `${id}-instructions` : undefined} tabIndex={onSelectRange ? 0 : undefined} {...selection.handlers}>
        <title id={`${id}-title`}>Log activity over time</title>
        <desc id={`${id}-description`}>Counts per bucket, starting at zero, drawn as {kind === 'bar' ? `bars, side by side: ${series.map((one) => one.label).join(', ')}` : `lines: ${series.map((one) => one.label).join(', ')}`}. {diamonds ? `Diamonds label flagged ${noun} counts.` : `Amber cells above the plot mark buckets with flagged ${noun}s; darker means more.`} Focus a time bucket for its values. All times are UTC.</desc>
        {[0, maximum / 2, maximum].map((value) => (
          <g key={value} className="timeline-axis">
            <line x1={LEFT} x2={right} y1={y(value)} y2={y(value)} />
            <text x={LEFT - 8} y={y(value) + 4} textAnchor="end">{new Intl.NumberFormat('en', { notation: 'compact', maximumFractionDigits: 1 }).format(value)}</text>
          </g>
        ))}
        <text className="timeline-axis-label" x={LEFT} y="18">Lines / bucket</text>
        {highlighted && <rect className={`timeline-selection${selection.preview ? ' timeline-preview' : ''}`} aria-label={selection.preview ? 'Range preview' : 'Applied time range'} x={bandLeft} y={TOP} width={bandRight - bandLeft} height={BOTTOM - TOP} />}
        {kind === 'bar' && <TimelineBars buckets={buckets} series={series} x={x} y={y} slot={slot} left={LEFT} right={right} />}
        {kind === 'line' && series.map((one) => (
          <g key={one.key} className={one.className} fill="none" strokeWidth="2" strokeDasharray={one.dash}>
            <polyline aria-label={`${one.label} lines`} points={buckets.map((bucket) => `${x(bucket)},${y(one.key === 'total' ? bucket.total : bucket.levels[one.key] ?? 0)}`).join(' ')} />
            {buckets.length === 1 && <circle cx={x(buckets[0])} cy={y(one.key === 'total' ? buckets[0].total : buckets[0].levels[one.key] ?? 0)} r="3" />}
          </g>
        ))}
        {buckets.map((bucket) => (
          <g key={bucket.start}>
            {bucket.flagged !== undefined && bucket.flagged > 0 && (diamonds ? (
              <g className="timeline-flag" aria-label={`${bucket.flagged} ${flagNoun(bucket.flagged)} at ${utcLabel(bucket.start)}`}>
                <title>{`${bucket.flagged} ${flagNoun(bucket.flagged)}`}</title>
                <path d={`M ${x(bucket)} 27 l 5 6 l -5 6 l -5 -6 Z`} />
                <text x={x(bucket) + (x(bucket) > right - 30 ? -9 : 9)} y="37" textAnchor={x(bucket) > right - 30 ? 'end' : 'start'}>{bucket.flagged}</text>
              </g>
            ) : (
              <rect
                className="timeline-flag"
                aria-label={`${bucket.flagged} ${flagNoun(bucket.flagged)} at ${utcLabel(bucket.start)}`}
                x={cellLeft(bucket)} y={STRIP_Y} width={cell} height={STRIP_HEIGHT} rx="2"
                opacity={0.3 + 0.7 * bucket.flagged / mostFlagged}
              ><title>{`${bucket.flagged} ${flagNoun(bucket.flagged)}`}</title></rect>
            ))}
            <circle
              className="timeline-hit"
              cx={x(bucket)} cy={y(bucket.total)} r="6"
              tabIndex={0} role="img" aria-label={bucketDetails(bucket, series, unit)}
              onFocus={() => setFocused(bucket.start)}
              onBlur={() => setFocused(null)}
              onMouseEnter={() => setHovered(bucket.start)}
              onMouseLeave={() => setHovered(null)}
            ><title>{bucketDetails(bucket, series, unit)}</title></circle>
          </g>
        ))}
        {indices.map((index) => {
          const bucket = buckets[index]
          const date = utcDate(bucket.start).toISOString()
          return (
            <text key={bucket.start} className="timeline-axis-label" x={x(bucket)} y={BOTTOM + 20} textAnchor={index === 0 && buckets.length > 1 ? 'start' : index === buckets.length - 1 && buckets.length > 1 ? 'end' : 'middle'}>
              <tspan x={x(bucket)}>{date.slice(11, 16)}</tspan>
              <tspan x={x(bucket)} dy="14">{date.slice(0, 10)}</tspan>
            </text>
          )
        })}
        {onSelectRange && selection.cursor !== null && <line className="timeline-cursor" x1={x(buckets[selection.cursor])} x2={x(buckets[selection.cursor])} y1={TOP} y2={BOTTOM} />}
      </svg>
      {previewRange && <p className="timeline-note" role="status">Range preview: {previewRange.start.replace('T', ' ')} – {previewRange.end.replace('T', ' ')} UTC. Release or confirm to apply.</p>}
      <p className="timeline-details" aria-live="polite">
        {selected ? bucketDetails(selected, series, unit) : 'Hover over or focus a time bucket to inspect its counts. All times are UTC.'}
      </p>
    </>
  )
}

export default TimelineChart
