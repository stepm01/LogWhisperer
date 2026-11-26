import type { HistogramBucket } from '../api'

export interface BarSeries {
  key: string
  label: string
  className: string
}

/**
 * Bars for the timeline (US-9-T-2): one bar per series in every bucket, side by
 * side and centered on the bucket's x position, from the zero line up to its
 * count. Uses the chart's own x and y scales, so bars and lines read the same.
 */
function TimelineBars({ buckets, series, x, y, slot, left, right }: {
  buckets: HistogramBucket[]
  series: readonly BarSeries[]
  x: (bucket: HistogramBucket) => number
  y: (value: number) => number
  /** Horizontal space per bucket; bars use 80% of it. */
  slot: number
  /** The plot's edges: the first and last buckets' bars are kept inside them. */
  left: number
  right: number
}) {
  const group = Math.max(series.length, slot * 0.8)
  const width = group / series.length
  const zero = y(0)
  return (
    <>
      {series.map((one, index) => (
        <g key={one.key} className={`timeline-bars ${one.className}`} aria-label={`${one.label} bars`}>
          {buckets.map((bucket) => {
            const value = one.key === 'total' ? bucket.total : bucket.levels[one.key] ?? 0
            const top = y(value)
            const center = Math.min(Math.max(x(bucket), left + group / 2), right - group / 2)
            return (
              <rect
                key={bucket.start}
                className="timeline-bar"
                data-count={value}
                x={center - group / 2 + index * width}
                y={top}
                width={width}
                height={zero - top}
              />
            )
          })}
        </g>
      ))}
    </>
  )
}

export default TimelineBars
