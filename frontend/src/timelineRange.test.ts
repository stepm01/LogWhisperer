import { describe, expect, it } from 'vitest'
import type { HistogramInterval, HistogramResponse } from './api'
import { INTERVAL_MS, overlappingBuckets, rangeForBuckets, utcTime } from './timelineRange'

describe('Timeline range bounds', () => {
  it.each([
    ['1m', '2008-11-09T23:59:00', '2008-11-10T00:00'],
    ['5m', '2008-11-09T23:55:00', '2008-11-10T00:04'],
    ['15m', '2008-11-09T23:45:00', '2008-11-10T00:14'],
    ['1h', '2008-11-09T23:00:00', '2008-11-10T00:59'],
    ['6h', '2008-11-09T18:00:00', '2008-11-10T05:59'],
    ['1d', '2008-11-09T00:00:00', '2008-11-10T23:59'],
  ] as const)('US-5-T-4 AC1 converts %s forward and reverse selections across midnight into inclusive minutes', (interval, start, end) => {
    const next = new Date(utcTime(start) + INTERVAL_MS[interval]).toISOString()
    const data: HistogramResponse = { interval, buckets: [start, next].map((time) => ({ start: time, total: 0, levels: {} })) }
    const expected = { start: start.slice(0, 16), end }
    expect(rangeForBuckets(data, 0, 1)).toEqual(expected)
    expect(rangeForBuckets(data, 1, 0)).toEqual(expected)
    expect(rangeForBuckets(data, -50, 100)).toEqual(expected)
    expect(utcTime(end) + 60_000).toBe(utcTime(start) + 2 * INTERVAL_MS[interval])
  })

  it.each(Object.keys(INTERVAL_MS) as HistogramInterval[])('US-5-T-4 AC1 converts a single %s bucket without including the next bucket', (interval) => {
    const start = '2008-11-09T00:00:00'
    const data: HistogramResponse = { interval, buckets: [{ start, total: 0, levels: {} }] }
    const range = rangeForBuckets(data, 0, 0)!
    expect(range.start).toBe('2008-11-09T00:00')
    expect(utcTime(range.end) + 60_000).toBe(utcTime(start) + INTERVAL_MS[interval])
    expect(utcTime('2008-11-09T01:00:00+01:00')).toBe(utcTime(start))
  })

  it('US-5-T-4 AC6 highlights intersecting buckets for exact and one-sided minute bounds', () => {
    const data: HistogramResponse = { interval: '15m', buckets: [0, 15, 30].map((minute) => ({ start: `2008-11-09T20:${String(minute).padStart(2, '0')}:00`, total: 0, levels: {} })) }
    const range = { start: '2008-11-09T20:07', end: '2008-11-09T20:29' }
    expect(overlappingBuckets(data, range)).toEqual([0, 1])
    expect(range).toEqual({ start: '2008-11-09T20:07', end: '2008-11-09T20:29' })
    expect(overlappingBuckets(data, { start: '2008-11-09T20:15', end: '' })).toEqual([1, 2])
    expect(overlappingBuckets(data, { start: '', end: '2008-11-09T20:14' })).toEqual([0, 0])
    expect(overlappingBuckets(data, { start: '', end: '' })).toBeNull()
    expect(overlappingBuckets(data, { start: '2008-11-10T00:00', end: '' })).toBeNull()
  })

  it('US-5-T-4 AC8 has no selectable bounds for an empty histogram or invalid endpoints', () => {
    expect(rangeForBuckets({ interval: '1m', buckets: [] }, 0, 0)).toBeNull()
    expect(rangeForBuckets({ interval: '1m', buckets: [{ start: 'invalid', total: 0, levels: {} }] }, 0, 0)).toBeNull()
    expect(rangeForBuckets({ interval: '1m', buckets: [] }, NaN, Infinity)).toBeNull()
  })
})
