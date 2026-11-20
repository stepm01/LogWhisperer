/** Synthetic UI fixture of #143's proposal, independent of uploaded files. */
import type { HistogramQuery, HistogramResponse } from '../api'

export const SAMPLE_HISTOGRAM: HistogramResponse = {
  interval: '15m',
  buckets: [
    { start: '2008-11-09T20:30:00', total: 812, levels: { INFO: 790, WARN: 22 }, flagged: 3 },
    { start: '2008-11-09T20:45:00', total: 420, levels: { INFO: 408, WARN: 10, ERROR: 2 }, flagged: 0 },
    { start: '2008-11-09T21:00:00', total: 0, levels: {}, flagged: 1 },
    { start: '2008-11-09T21:15:00', total: 960, levels: { INFO: 810, WARN: 140, ERROR: 10 }, flagged: 8 },
    { start: '2008-11-09T21:30:00', total: 540, levels: { INFO: 518, WARN: 20, ERROR: 2 }, flagged: 2 },
    { start: '2008-11-09T21:45:00', total: 180, levels: { INFO: 180 }, flagged: 0 },
  ],
}

/** Fixed sample, deliberately not a query simulator; the UI labels that limitation. */
export function mockHistogram(_query: HistogramQuery, signal?: AbortSignal): Promise<HistogramResponse> {
  return new Promise((resolve, reject) => {
    const abort = () => {
      clearTimeout(timer)
      reject(new DOMException('Request cancelled.', 'AbortError'))
    }
    const timer = setTimeout(() => {
      signal?.removeEventListener('abort', abort)
      resolve(structuredClone(SAMPLE_HISTOGRAM))
    }, 150)
    if (signal?.aborted) abort()
    else signal?.addEventListener('abort', abort, { once: true })
  })
}
