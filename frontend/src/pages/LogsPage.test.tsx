import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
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
  file_id: 'file', line_no: 1, timestamp: '2008-11-09T20:35:18', pid: 143, level: 'WARN',
  component: 'dfs.DataNode', message: 'Packet warning', raw: 'original line', parsed: true, block_ids: ['blk_1'],
}
const block = { block_id: 'blk_1', score: 1, flagged: true, first_line: 1, last_line: 51, line_count: 2 }

beforeEach(() => {
  vi.resetAllMocks()
  // jsdom has no layout/scroll implementation; exercise the real navigation callbacks.
  HTMLElement.prototype.scrollIntoView = vi.fn()
  window.history.replaceState(null, '', '/logs/file')
  vi.mocked(fetchFlaggedBlocks).mockResolvedValue(new Map([['blk_1', 1]]))
  vi.mocked(getAnomalies).mockResolvedValue({ total: 1, page: 1, page_size: 10, model: 'fake-model', items: [block] })
  vi.mocked(getLogs).mockImplementation(async (query) => ({
    total: 120, page: query.page ?? 1, page_size: query.page_size ?? 50,
    items: [{ ...line, line_no: ((query.page ?? 1) - 1) * (query.page_size ?? 50) + 1 }],
  }))
  vi.mocked(getHistogram).mockResolvedValue(SAMPLE_HISTOGRAM)
})

describe('Log page timeline integration', () => {
  it('US-5-T-3 AC5 and AC10 keeps timeline filters in sync without requesting again on pagination', async () => {
    window.history.replaceState(null, '', '/logs/file?q=packet&level=WARN&start=2008-11-09T20:30&end=2008-11-09T21:00&block=blk_1')
    render(<LogsPage fileId="file" />)
    const chart = await screen.findByRole('group', { name: /Log activity over time/ })
    expect(getHistogram).toHaveBeenLastCalledWith({
      file_id: 'file', q: 'packet', level: ['WARN'], start: '2008-11-09T20:30:00', end: '2008-11-09T21:00:59', block_id: ['blk_1'],
    }, expect.any(AbortSignal))
    const table = screen.getByRole('columnheader', { name: 'Timestamp (UTC)' }).closest('table')!
    expect(chart.compareDocumentPosition(table) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    fireEvent.click(screen.getAllByRole('button', { name: /Next/ })[0])
    await waitFor(() => expect(getLogs).toHaveBeenLastCalledWith(expect.objectContaining({ page: 2 }), expect.any(AbortSignal)))
    fireEvent.change(screen.getByRole('combobox', { name: 'Rows per page' }), { target: { value: '100' } })
    await waitFor(() => expect(getLogs).toHaveBeenLastCalledWith(expect.objectContaining({ page_size: 100 }), expect.any(AbortSignal)))
    expect(getHistogram).toHaveBeenCalledOnce()
    fireEvent.click(within(screen.getByRole('search', { name: 'Filter lines' })).getByRole('checkbox', { name: 'ERROR' }))
    await waitFor(() => expect(getHistogram).toHaveBeenLastCalledWith(expect.objectContaining({ level: ['WARN', 'ERROR'] }), expect.any(AbortSignal)))
    expect(screen.getByRole('region', { name: 'Ask about these logs' })).toBeVisible()
  })

  it('US-5-T-3 AC6 keeps the table and question panel visible when the histogram fails', async () => {
    vi.mocked(getHistogram).mockRejectedValueOnce(new Error('Histogram search failed'))
    render(<LogsPage fileId="file" />)
    expect(await screen.findByText('Histogram search failed')).toBeVisible()
    expect(await screen.findByRole('columnheader', { name: 'Timestamp (UTC)' })).toBeVisible()
    expect(screen.getByRole('textbox', { name: 'Question' })).toBeVisible()
    expect(screen.queryByText('Sample timeline data')).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Retry timeline' }))
    expect(await screen.findByRole('group', { name: /Log activity over time/ })).toBeVisible()
  })

  it('US-5-T-3 AC7 waits for flagged IDs and passes exactly those IDs to the timeline', async () => {
    window.history.replaceState(null, '', '/logs/file?flagged=1')
    let resolve!: (flags: Map<string, number>) => void
    vi.mocked(fetchFlaggedBlocks).mockReturnValue(new Promise((yes) => { resolve = yes }))
    render(<LogsPage fileId="file" />)
    expect(getHistogram).not.toHaveBeenCalled()
    expect(screen.getByRole('region', { name: 'Activity over time' })).toHaveTextContent('Loading flagged blocks…')
    await act(async () => resolve(new Map([['blk_1', 1], ['blk_-2', 0.5]])))
    await waitFor(() => expect(getHistogram).toHaveBeenCalledOnce())
    expect(getHistogram).toHaveBeenLastCalledWith(expect.objectContaining({ block_id: ['blk_1', 'blk_-2'] }), expect.any(AbortSignal))
  })

  it.each(['empty', 'too many', 'failed'] as const)('US-5-T-3 AC7 never sends an unfiltered histogram when flagged blocks are %s', async (mode) => {
    window.history.replaceState(null, '', '/logs/file?flagged=1')
    if (mode === 'failed') vi.mocked(fetchFlaggedBlocks).mockRejectedValue(new Error('Failed'))
    else vi.mocked(fetchFlaggedBlocks).mockResolvedValue(new Map(mode === 'empty' ? [] : Array.from({ length: 201 }, (_, index) => [`blk_${index}`, 1])))
    render(<LogsPage fileId="file" />)
    const timeline = screen.getByRole('region', { name: 'Activity over time' })
    const expected = mode === 'empty' ? 'No timestamped lines match these filters.' : mode === 'failed' ? 'Could not load flagged blocks.' : 'Only lines in flagged blocks is available for up to 200 flagged blocks.'
    await waitFor(() => expect(timeline).toHaveTextContent(expected))
    expect(getHistogram).not.toHaveBeenCalled()
    expect(getLogs).not.toHaveBeenCalled()
  })

  it('US-5-T-3 AC10 preserves anomaly selection, asking questions and cited-line navigation', async () => {
    vi.mocked(askQuestion).mockResolvedValue({
      status: 'answered', answer: 'The packet was dropped (line 51).', query: {}, lines: [{ ...line, line_no: 51 }], model: 'fake', took_ms: 1,
    })
    render(<LogsPage fileId="file" />)
    fireEvent.click(await screen.findByRole('button', { name: 'blk_1' }))
    await waitFor(() => expect(getHistogram).toHaveBeenLastCalledWith(expect.objectContaining({ block_id: ['blk_1'] }), expect.any(AbortSignal)))
    expect(new URLSearchParams(window.location.search).get('block')).toBe('blk_1')
    fireEvent.change(screen.getByRole('textbox', { name: 'Question' }), { target: { value: 'What happened?' } })
    fireEvent.click(screen.getByRole('button', { name: 'Ask' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Line 51' }))
    await waitFor(() => expect(getLogs).toHaveBeenLastCalledWith(expect.objectContaining({ page: 2, block_id: undefined }), expect.any(AbortSignal)))
    expect(new URLSearchParams(window.location.search).has('block')).toBe(false)
    expect(screen.getByRole('row', { name: /51.*Packet warning/ })).toHaveClass('row-focused')
    await waitFor(() => expect(getHistogram).toHaveBeenLastCalledWith({ file_id: 'file' }, expect.any(AbortSignal)))
  })
})


describe('Block explanations', () => {
  const summary = {
    status: 'summarized',
    sentences: [{ text: 'The packet was dropped.', line_nos: [51] }],
    model: 'fake-model',
    took_ms: 1,
  }

  afterEach(() => vi.unstubAllGlobals())

  it('US-7-T-3 AC1 loads and displays a cited summary for the requested row', async () => {
    vi.mocked(getAnomalies).mockResolvedValue({
      total: 2, page: 1, page_size: 10, model: 'fake-model',
      items: [block, { ...block, block_id: 'bgl_node_R02:J12' }],
    })
    let respond!: (response: Response) => void
    const fetchSummary = vi.fn(() => new Promise<Response>((resolve) => { respond = resolve }))
    vi.stubGlobal('fetch', fetchSummary)
    render(<LogsPage fileId="file" />)
    const explain = await screen.findByRole('button', { name: 'Explain bgl_node_R02:J12' })
    expect(fetchSummary).not.toHaveBeenCalled()
    const row = within(explain.closest('tr')!)
    fireEvent.click(explain)
    expect(explain).toBeDisabled()
    expect(row.getByRole('status')).toHaveTextContent('Loading explanation')
    expect(fetchSummary).toHaveBeenCalledWith(
      expect.stringContaining('/api/anomalies/bgl_node_R02%3AJ12/summary?file_id=file'),
      { signal: expect.any(AbortSignal) },
    )
    await act(async () => respond(Response.json(summary)))
    expect(row.getByText('The packet was dropped.')).toBeVisible()
    expect(row.getByRole('button', { name: 'Line 51' })).toBeVisible()
    expect(screen.getByRole('button', { name: 'Explain blk_1' })).toBeEnabled()
  })

  it('US-7-T-3 AC2 displays the insufficient-evidence message', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(
      Response.json({ ...summary, status: 'insufficient_evidence', sentences: [] }),
    ))
    render(<LogsPage fileId="file" />)
    fireEvent.click(await screen.findByRole('button', { name: 'Explain blk_1' }))
    expect(await screen.findByText('Not enough evidence to explain this block')).toBeVisible()
  })

  it('US-7-T-3 AC3 reports model unavailability and allows retrying', async () => {
    vi.stubGlobal('fetch', vi.fn()
      .mockResolvedValueOnce(Response.json({}, { status: 502 }))
      .mockResolvedValueOnce(Response.json(summary)))
    render(<LogsPage fileId="file" />)
    fireEvent.click(await screen.findByRole('button', { name: 'Explain blk_1' }))
    expect(await screen.findByText('The language model is unavailable.')).toBeVisible()
    fireEvent.click(screen.getByRole('button', { name: 'Explain blk_1' }))
    expect(await screen.findByRole('button', { name: 'Line 51' })).toBeVisible()
  })

  it('US-7-T-3 AC4 jumps to a cited line even when filters would hide it', async () => {
    window.history.replaceState(null, '', '/logs/file?q=packet&block=blk_1')
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(Response.json(summary)))
    render(<LogsPage fileId="file" />)
    fireEvent.click(await screen.findByRole('button', { name: 'Explain blk_1' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Line 51' }))
    expect(await screen.findByRole('row', { name: /51.*Packet warning/ })).toHaveClass('row-focused')
    expect(getLogs).toHaveBeenLastCalledWith(
      expect.objectContaining({ page: 2, q: undefined, block_id: undefined }),
      expect.any(AbortSignal),
    )
    const params = new URLSearchParams(window.location.search)
    expect(params.get('page')).toBe('2')
    expect(params.has('q')).toBe(false)
    expect(params.has('block')).toBe(false)
  })
})
