import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { toLogsQuery } from './logParams'
import { SAMPLE_HISTOGRAM, mockHistogram } from './mocks/mockHistogram'

beforeEach(() => {
  vi.resetModules()
  vi.stubEnv('VITE_MOCK_HISTOGRAM', 'false')
})
afterEach(() => {
  vi.unstubAllGlobals()
  vi.unstubAllEnvs()
  vi.useRealTimers()
})

describe('Histogram client', () => {
  it('US-5-T-3 AC4 sends the table filters with inclusive bounds and repeated values but no pagination', async () => {
    const fetch = vi.fn().mockResolvedValue({ ok: true, json: async () => SAMPLE_HISTOGRAM })
    vi.stubGlobal('fetch', fetch)
    const { getHistogram } = await import('./api')
    const query = toLogsQuery('file /1', {
      page: 4, pageSize: 200, block: null, flaggedOnly: true,
      filters: { q: ' exception ', levels: ['WARN', 'ERROR'], start: '2008-11-09T20:30', end: '2008-11-09T21:00' },
    }, ['blk_1', 'blk_-2'])
    const controller = new AbortController()
    await expect(getHistogram({ ...query, interval: '15m' }, controller.signal)).resolves.toEqual(SAMPLE_HISTOGRAM)
    const [url, init] = fetch.mock.calls[0]
    const params = new URL(url).searchParams
    expect(new URL(url).pathname).toBe('/api/logs/histogram')
    expect(Object.fromEntries(['file_id', 'q', 'start', 'end', 'interval'].map((key) => [key, params.get(key)]))).toEqual({ file_id: 'file /1', q: 'exception', start: '2008-11-09T20:30:00', end: '2008-11-09T21:00:59', interval: '15m' })
    expect(params.getAll('level')).toEqual(['WARN', 'ERROR'])
    expect(params.getAll('block_id')).toEqual(['blk_1', 'blk_-2'])
    expect(params.has('page')).toBe(false)
    expect(params.has('page_size')).toBe(false)
    expect(init.signal).toBe(controller.signal)
  })

  it('US-5-T-3 AC4 propagates server errors and cancellation without a sample fallback', async () => {
    const fetch = vi.fn().mockResolvedValue({ ok: false, status: 500, json: async () => ({ detail: 'Internal Server Error' }) })
    vi.stubGlobal('fetch', fetch)
    const { getHistogram } = await import('./api')
    await expect(getHistogram({ file_id: 'file' })).rejects.toMatchObject({ status: 500 })
    const abort = new DOMException('Cancelled', 'AbortError')
    fetch.mockRejectedValueOnce(abort)
    await expect(getHistogram({ file_id: 'file' })).rejects.toBe(abort)
    fetch.mockRejectedValueOnce(new TypeError('Network down'))
    await expect(getHistogram({ file_id: 'file' })).rejects.toMatchObject({ status: 0 })
  })

  it('US-5-T-3 AC8 serves the proposed typed fixture only with an explicit mock flag', async () => {
    vi.stubEnv('VITE_MOCK_HISTOGRAM', 'true')
    const fetch = vi.fn()
    vi.stubGlobal('fetch', fetch)
    const { getHistogram } = await import('./api')
    await expect(getHistogram({ file_id: 'arbitrary-file' })).resolves.toEqual(SAMPLE_HISTOGRAM)
    expect(fetch).not.toHaveBeenCalled()
    expect(SAMPLE_HISTOGRAM.buckets).toContainEqual({ start: '2008-11-09T21:00:00', total: 0, levels: {}, flagged: 1 })
  })

  it('US-5-T-3 AC8 cancels the sample both before and during the simulated request', async () => {
    vi.useFakeTimers()
    const controller = new AbortController()
    const pending = mockHistogram({ file_id: 'file' }, controller.signal)
    const assertion = expect(pending).rejects.toMatchObject({ name: 'AbortError' })
    controller.abort()
    await assertion
    await expect(mockHistogram({ file_id: 'file' }, controller.signal)).rejects.toMatchObject({ name: 'AbortError' })
    expect(vi.getTimerCount()).toBe(0)
  })
})
