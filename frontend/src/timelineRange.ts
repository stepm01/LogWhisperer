import type { HistogramInterval, HistogramResponse } from './api'
import type { Filters } from './logParams'

export type TimelineRange = Pick<Filters, 'start' | 'end'>
export const INTERVAL_MS: Record<HistogramInterval, number> = {
  '1m': 60_000, '5m': 300_000, '15m': 900_000,
  '1h': 3_600_000, '6h': 21_600_000, '1d': 86_400_000,
}

/** Both API timestamps and minute-only URL values represent UTC. */
export function utcTime(value: string): number {
  return new Date(/(?:Z|[+-]\d{2}:?\d{2})$/i.test(value) ? value : `${value}Z`).getTime()
}

/** End names the bucket's final minute; toLogsQuery adds its inclusive :59. */
export function rangeForBuckets(data: HistogramResponse, anchor: number, cursor: number): TimelineRange | null {
  if (!data.buckets.length || !Number.isFinite(anchor) || !Number.isFinite(cursor)) return null
  const clamp = (index: number) => Math.max(0, Math.min(data.buckets.length - 1, Math.round(index)))
  const low = Math.min(clamp(anchor), clamp(cursor))
  const high = Math.max(clamp(anchor), clamp(cursor))
  const start = utcTime(data.buckets[low].start)
  const end = utcTime(data.buckets[high].start) + INTERVAL_MS[data.interval] - 60_000
  if (!Number.isFinite(start) || !Number.isFinite(end)) return null
  return { start: new Date(start).toISOString().slice(0, 16), end: new Date(end).toISOString().slice(0, 16) }
}

/** Highlight intersecting buckets without changing exact manually entered bounds. */
export function overlappingBuckets(data: HistogramResponse, range?: TimelineRange): [number, number] | null {
  if (!range || (!range.start && !range.end)) return null
  const start = range.start ? utcTime(range.start) : -Infinity
  const end = range.end ? utcTime(range.end) + 59_000 : Infinity
  const matching = data.buckets.flatMap((bucket, index) => {
    const time = utcTime(bucket.start)
    return time <= end && time + INTERVAL_MS[data.interval] > start ? [index] : []
  })
  return matching.length ? [matching[0], matching[matching.length - 1]] : null
}
