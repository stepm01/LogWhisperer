import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fetchFlaggedBlocks } from '../anomalies'
import { askQuestion, getAnomalies, getHistogram, getLogs, type LogLine } from '../api'
import { SAMPLE_HISTOGRAM } from '../mocks/mockHistogram'
import LogsPage from './LogsPage'

vi.mock('../api', async (original) => ({
  ...await original<typeof import('../api')>(),
  askQuestion: vi.fn(), getLogs: vi.fn(), getHistogram: vi.fn(), getAnomalies: vi.fn(), MOCK_HISTOGRAM: false,
}))
vi.mock('../anomalies', async (original) => ({
  ...await original<typeof import('../anomalies')>(), fetchFlaggedBlocks: vi.fn(),
}))

const line: LogLine = {
  file_id: 'file', line_no: 1, timestamp: '2008-11-09T20:35:18', pid: 1, level: 'WARN',
  component: 'dfs.DataNode', message: 'Packet warning', raw: 'original', parsed: true, block_ids: ['blk_1'],
}

beforeEach(() => {
  vi.resetAllMocks()
  HTMLElement.prototype.scrollIntoView = vi.fn()
  window.history.replaceState(null, '', '/logs/file')
  vi.mocked(fetchFlaggedBlocks).mockResolvedValue(new Map([['blk_1', 1], ['blk_2', 0.5]]))
  vi.mocked(getAnomalies).mockResolvedValue({ total: 0, page: 1, page_size: 10, model: 'fake', items: [] })
  vi.mocked(getLogs).mockImplementation(async (query) => ({
    total: query.start || query.end ? 2 : 250, page: query.page ?? 1, page_size: query.page_size ?? 50,
    items: [line, { ...line, line_no: 2 }],
  }))
  vi.mocked(getHistogram).mockResolvedValue(SAMPLE_HISTOGRAM)
  vi.mocked(askQuestion).mockResolvedValue({ status: 'answered', answer: 'Packet warning (line 1).', lines: [line], query: {}, model: 'fake', took_ms: 0 })
})

function plot() { return screen.getByRole('group', { name: /Log activity over time/ }) }
async function applyFirstTwoBuckets() {
  const chart = await screen.findByRole('group', { name: /Log activity over time/ })
  fireEvent.focus(chart)
  for (const key of ['Home', 'Enter', 'ArrowRight', 'Enter']) fireEvent.keyDown(chart, { key })
}

describe('Timeline range on the log page', () => {
  it.each(['block=blk_1', 'flagged=1'])('US-5-T-4 AC5 applies a range to URL, fields and count while preserving %s and other filters', async (mode) => {
    window.history.replaceState(null, '', `/logs/file?page=2&size=100&q=packet&level=WARN&${mode}`)
    render(<LogsPage fileId="file" />)
    await applyFirstTwoBuckets()
    const params = new URLSearchParams(window.location.search)
    expect(params.get('start')).toBe('2008-11-09T20:30')
    expect(params.get('end')).toBe('2008-11-09T20:59')
    expect(params.get('page')).toBeNull()
    expect(params.get('size')).toBe('100')
    expect(params.get('q')).toBe('packet')
    expect(params.getAll('level')).toEqual(['WARN'])
    expect(params.get(mode.split('=')[0])).toBe(mode.split('=')[1])
    expect(screen.getByLabelText('From (UTC)')).toHaveValue('2008-11-09T20:30')
    expect(screen.getByLabelText('To (UTC)')).toHaveValue('2008-11-09T20:59')
    await waitFor(() => expect(getLogs).toHaveBeenLastCalledWith(expect.objectContaining({
      file_id: 'file', page: 1, page_size: 100, q: 'packet', level: ['WARN'],
      start: '2008-11-09T20:30:00', end: '2008-11-09T20:59:59', block_id: mode.startsWith('block=') ? ['blk_1'] : ['blk_1', 'blk_2'],
    }), expect.any(AbortSignal)))
    await waitFor(() => expect(document.querySelector('.toolbar .count')).toHaveTextContent('Showing 1–2 of 2 matching lines'))
    expect(await screen.findByLabelText('Applied time range')).toBeVisible()
  })

  it('US-5-T-4 AC6 synchronizes manual and external URL time changes without expanding exact minute values', async () => {
    render(<LogsPage fileId="file" />)
    await screen.findByRole('group', { name: /Log activity over time/ })
    fireEvent.change(screen.getByLabelText('From (UTC)'), { target: { value: '2008-11-09T20:37' } })
    await waitFor(() => expect(new URLSearchParams(window.location.search).get('start')).toBe('2008-11-09T20:37'))
    expect(await screen.findByLabelText('Applied time range')).toBeVisible()
    expect(screen.getByText(/Selected range:/)).toHaveTextContent('2008-11-09 20:37 – End of file UTC')
    fireEvent.change(screen.getByLabelText('To (UTC)'), { target: { value: '2008-11-09T21:01' } })
    await waitFor(() => expect(getHistogram).toHaveBeenLastCalledWith(expect.objectContaining({ start: '2008-11-09T20:37:00', end: '2008-11-09T21:01:59' }), expect.any(AbortSignal)))
    act(() => {
      window.history.replaceState(null, '', '/logs/file?end=2008-11-09T20:44')
      window.dispatchEvent(new PopStateEvent('popstate'))
    })
    expect(screen.getByLabelText('From (UTC)')).toHaveValue('')
    expect(screen.getByLabelText('To (UTC)')).toHaveValue('2008-11-09T20:44')
    expect(await screen.findByLabelText('Applied time range')).toBeVisible()
    expect(new URLSearchParams(window.location.search).get('end')).toBe('2008-11-09T20:44')
  })

  it('US-5-T-4 AC3 drops unfinished keyboard selection when the query changes', async () => {
    render(<LogsPage fileId="file" />)
    await screen.findByRole('group', { name: /Log activity over time/ })
    fireEvent.focus(plot())
    fireEvent.keyDown(plot(), { key: 'Enter' })
    fireEvent.keyDown(plot(), { key: 'End' })
    expect(screen.getByLabelText('Range preview')).toBeVisible()
    act(() => {
      window.history.replaceState(null, '', '/logs/file?q=other')
      window.dispatchEvent(new PopStateEvent('popstate'))
    })
    await screen.findByRole('group', { name: /Log activity over time/ })
    expect(screen.queryByLabelText('Range preview')).not.toBeInTheDocument()
    fireEvent.focus(plot())
    fireEvent.keyDown(plot(), { key: 'Enter' })
    expect(new URLSearchParams(window.location.search).has('start')).toBe(false)
    expect(new URLSearchParams(window.location.search).get('q')).toBe('other')
  })

  it.each(['loading', 'empty', 'error'] as const)('US-5-T-4 AC7 clears time filters from a %s timeline while preserving other filters', async (state) => {
    window.history.replaceState(null, '', '/logs/file?start=2008-11-09T20:30&end=2008-11-09T20:59&q=packet&level=WARN&block=blk_1&size=100')
    if (state === 'loading') vi.mocked(getHistogram).mockReturnValueOnce(new Promise(() => {}))
    else if (state === 'empty') vi.mocked(getHistogram).mockResolvedValueOnce({ interval: '1m', buckets: [] })
    else vi.mocked(getHistogram).mockRejectedValueOnce(new Error('Histogram failed'))
    render(<LogsPage fileId="file" />)
    if (state === 'empty') await screen.findByText('No timestamped lines match these filters.')
    if (state === 'error') await screen.findByText('Histogram failed')
    fireEvent.click(screen.getByRole('button', { name: 'Clear range' }))
    const params = new URLSearchParams(window.location.search)
    expect(params.has('start')).toBe(false)
    expect(params.has('end')).toBe(false)
    expect(params.get('q')).toBe('packet')
    expect(params.get('level')).toBe('WARN')
    expect(params.get('block')).toBe('blk_1')
    expect(params.get('size')).toBe('100')
    await waitFor(() => expect(getHistogram).toHaveBeenLastCalledWith({ file_id: 'file', q: 'packet', level: ['WARN'], block_id: ['blk_1'] }, expect.any(AbortSignal)))
    expect(await screen.findByRole('group', { name: /Log activity over time/ })).toBeVisible()
    expect(screen.queryByLabelText('Applied time range')).not.toBeInTheDocument()
  })

  it.each(['Clear filters', 'citation'])('US-5-T-4 AC7 removes the range highlight through %s navigation', async (action) => {
    window.history.replaceState(null, '', '/logs/file?start=2008-11-09T20:30&end=2008-11-09T20:59')
    render(<LogsPage fileId="file" />)
    expect(await screen.findByLabelText('Applied time range')).toBeVisible()
    if (action === 'Clear filters') fireEvent.click(screen.getByRole('button', { name: 'Clear filters' }))
    else {
      fireEvent.change(screen.getByRole('textbox', { name: 'Question' }), { target: { value: 'What happened?' } })
      fireEvent.click(screen.getByRole('button', { name: 'Ask' }))
      fireEvent.click(await screen.findByRole('button', { name: 'Line 1' }))
    }
    await screen.findByRole('group', { name: /Log activity over time/ })
    expect(screen.queryByLabelText('Applied time range')).not.toBeInTheDocument()
    expect(screen.queryByText(/Selected range:/)).not.toBeInTheDocument()
    expect(new URLSearchParams(window.location.search).has('start')).toBe(false)
  })
})
