import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { getHistogram, type HistogramResponse } from '../api'
import { SAMPLE_HISTOGRAM } from '../mocks/mockHistogram'
import LogTimeline from './LogTimeline'

vi.mock('../api', async (original) => ({ ...await original<typeof import('../api')>(), getHistogram: vi.fn(), MOCK_HISTOGRAM: true }))

const get = vi.mocked(getHistogram)
beforeEach(() => get.mockReset())

function deferred() {
  let resolve!: (data: HistogramResponse) => void
  let reject!: (error: Error) => void
  const promise = new Promise<HistogramResponse>((yes, no) => { resolve = yes; reject = no })
  return { promise, resolve, reject }
}

describe('Timeline requests', () => {
  it('US-5-T-3 AC5 hides previous results on filter change and ignores late successes and errors', async () => {
    const first = deferred()
    const second = deferred()
    const third = deferred()
    get.mockReturnValueOnce(first.promise).mockReturnValueOnce(second.promise).mockReturnValueOnce(third.promise)
    const { rerender, unmount } = render(<LogTimeline query={{ file_id: 'one' }} />)
    const firstSignal = get.mock.calls[0][1]!
    rerender(<LogTimeline query={{ file_id: 'two', level: ['WARN'] }} />)
    expect(firstSignal.aborted).toBe(true)
    await act(async () => first.resolve(SAMPLE_HISTOGRAM))
    expect(screen.queryByRole('group', { name: /Log activity over time/ })).not.toBeInTheDocument()
    expect(screen.getByText('Loading timeline…')).toBeVisible()
    await act(async () => second.resolve(SAMPLE_HISTOGRAM))
    expect(screen.getByRole('group', { name: /Log activity over time/ })).toBeVisible()
    rerender(<LogTimeline query={{ file_id: 'two', q: 'new query' }} />)
    expect(screen.queryByRole('group', { name: /Log activity over time/ })).not.toBeInTheDocument()
    const thirdSignal = get.mock.calls[2][1]!
    unmount()
    expect(thirdSignal.aborted).toBe(true)
    await act(async () => third.reject(new Error('Obsolete error')))
  })

  it('US-5-T-3 AC5 ignores an obsolete failure while a new request succeeds', async () => {
    const old = deferred()
    get.mockReturnValueOnce(old.promise).mockResolvedValueOnce(SAMPLE_HISTOGRAM)
    const { rerender } = render(<LogTimeline query={{ file_id: 'file' }} />)
    rerender(<LogTimeline query={{ file_id: 'file', q: 'changed' }} />)
    await screen.findByRole('group', { name: /Log activity over time/ })
    await act(async () => old.reject(new Error('Obsolete error')))
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    expect(screen.getByRole('group', { name: /Log activity over time/ })).toBeVisible()
  })

  it('US-5-T-3 AC6 distinguishes loading, failure, retry and empty states', async () => {
    const pending = deferred()
    get.mockReturnValueOnce(pending.promise).mockResolvedValueOnce({ interval: '1m', buckets: [] })
    render(<LogTimeline query={{ file_id: 'file' }} />)
    expect(screen.getByRole('status')).toHaveTextContent('Loading timeline…')
    await act(async () => pending.reject(new Error('Search unavailable')))
    expect(screen.getByRole('alert')).toHaveTextContent('Search unavailable')
    fireEvent.click(screen.getByRole('button', { name: 'Retry timeline' }))
    expect(await screen.findByText('No timestamped lines match these filters.')).toBeVisible()
    expect(get).toHaveBeenCalledTimes(2)
  })

  it('US-5-T-3 AC8 labels sample counts as independent and explains proposed flag filtering', async () => {
    get.mockResolvedValue(SAMPLE_HISTOGRAM)
    render(<LogTimeline query={{ file_id: 'file' }} />)
    expect(screen.getByText('Sample timeline data')).toBeVisible()
    expect(screen.getByText(/Fixed sample counts, independent/)).toBeVisible()
    await waitFor(() => expect(screen.getByText(/search, level and block filters apply only to line counts/)).toBeVisible())
  })
})
