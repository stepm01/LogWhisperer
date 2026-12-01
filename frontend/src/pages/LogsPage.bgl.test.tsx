import { render, screen, within } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fetchFlaggedBlocks } from '../anomalies'
import { getAnomalies, getHistogram, getLogs, type LogLine, type UploadResponse } from '../api'
import { SAMPLE_HISTOGRAM } from '../mocks/mockHistogram'
import LogsPage from './LogsPage'

vi.mock('../api', async (original) => ({
  ...(await original<typeof import('../api')>()),
  askQuestion: vi.fn(),
  getLogs: vi.fn(),
  getHistogram: vi.fn(),
  getAnomalies: vi.fn(),
  MOCK_HISTOGRAM: false,
}))
vi.mock('../anomalies', async (original) => ({
  ...(await original<typeof import('../anomalies')>()),
  fetchFlaggedBlocks: vi.fn(),
}))

const NODE = 'bgl_node_R02-M1-N0-C:J12-U11'

const bglLine: LogLine = {
  file_id: 'file',
  line_no: 1,
  timestamp: '2005-06-03T15:42:50',
  pid: null,
  level: 'SEVERE',
  component: 'KERNEL',
  message: 'instruction cache parity error corrected',
  raw: 'original line',
  parsed: true,
  block_ids: [NODE],
}

const bglUnit = { block_id: NODE, score: 1, flagged: true, first_line: 1, last_line: 9, line_count: 4 }

const upload: UploadResponse = {
  file_id: 'file',
  filename: 'bgl_demo.log',
  format: 'bgl',
  lines_total: 9,
  lines_parsed: 9,
  lines_unparsed: 0,
}

/** The page reads the upload result from history state, as the upload page leaves it. */
function openPage(state: unknown = null, search = '') {
  window.history.replaceState(state, '', `/logs/file${search}`)
  return render(<LogsPage fileId="file" />)
}

function levelChoices(): string[] {
  const search = screen.getByRole('search', { name: 'Filter lines' })
  return within(search)
    .getAllByRole('checkbox')
    .map((box) => box.closest('label')?.textContent?.trim() ?? '')
}

beforeEach(() => {
  vi.resetAllMocks()
  HTMLElement.prototype.scrollIntoView = vi.fn()
  vi.mocked(fetchFlaggedBlocks).mockResolvedValue(new Map([[NODE, 1]]))
  vi.mocked(getAnomalies).mockResolvedValue({
    total: 1, page: 1, page_size: 10, model: 'lookup-rule-bgl-v1', items: [bglUnit],
  })
  vi.mocked(getLogs).mockResolvedValue({ total: 1, page: 1, page_size: 50, items: [bglLine] })
  vi.mocked(getHistogram).mockResolvedValue(SAMPLE_HISTOGRAM)
})

describe('A BGL file on the log screens', () => {
  it('US-8-T-5 AC5 offers the BGL levels when the upload says the file is BGL', async () => {
    openPage({ upload })
    expect(await screen.findByRole('heading', { name: 'bgl_demo.log' })).toBeVisible()
    expect(levelChoices()).toEqual(['INFO', 'WARNING', 'SEVERE', 'ERROR', 'FATAL', 'FAILURE'])
  })

  it('US-8-T-5 AC5 keeps the three HDFS levels for an HDFS upload', async () => {
    vi.mocked(fetchFlaggedBlocks).mockResolvedValue(new Map([['blk_1', 1]]))
    openPage({ upload: { ...upload, format: 'hdfs', filename: 'hdfs_demo.log' } })
    expect(await screen.findByRole('heading', { name: 'hdfs_demo.log' })).toBeVisible()
    expect(levelChoices()).toEqual(['INFO', 'WARN', 'ERROR'])
  })

  it('US-8-T-5 AC6 still offers the BGL levels after a reload, from the scored unit IDs', async () => {
    openPage(null)
    expect(await screen.findByRole('button', { name: NODE })).toBeVisible()
    expect(levelChoices()).toEqual(['INFO', 'WARNING', 'SEVERE', 'ERROR', 'FATAL', 'FAILURE'])
  })

  it('US-8-T-5 AC7 sends no request of its own for the format', async () => {
    openPage({ upload })
    expect(await screen.findByRole('heading', { name: 'bgl_demo.log' })).toBeVisible()
    // Only the timeline's own filtered histogram; US-5-T-3 forbids an unfiltered one.
    for (const call of vi.mocked(getHistogram).mock.calls) {
      expect(call[0]).toEqual(expect.objectContaining({ file_id: 'file' }))
    }
    expect(vi.mocked(getHistogram).mock.calls.length).toBeLessThanOrEqual(1)
  })

  it('US-8-T-5 AC7 falls back to the HDFS levels when nothing says what the format is', async () => {
    vi.mocked(fetchFlaggedBlocks).mockResolvedValue(new Map())
    vi.mocked(getAnomalies).mockResolvedValue({ total: 0, page: 1, page_size: 10, model: '', items: [] })
    // Nothing scored and no unit ID on any line: the format is genuinely unknown.
    vi.mocked(getLogs).mockResolvedValue({
      total: 1, page: 1, page_size: 50,
      items: [{ ...bglLine, level: null, parsed: false, block_ids: [] }],
    })
    openPage(null)
    expect(await screen.findByRole('columnheader', { name: 'Timestamp (UTC)' })).toBeVisible()
    expect(levelChoices()).toEqual(['INFO', 'WARN', 'ERROR'])
  })

  it('US-8-T-5 AC6 offers the BGL levels when scored nodes exist but none is flagged', async () => {
    // A direct visit with no upload history: fetchFlaggedBlocks is empty, so the
    // format has to come from the IDs on the lines themselves.
    vi.mocked(fetchFlaggedBlocks).mockResolvedValue(new Map())
    vi.mocked(getAnomalies).mockResolvedValue({
      total: 1, page: 1, page_size: 10, model: 'lookup-rule-bgl-v1',
      items: [{ ...bglUnit, flagged: false }],
    })
    openPage(null, '?level=SEVERE')
    expect(await screen.findByRole('columnheader', { name: 'Timestamp (UTC)' })).toBeVisible()
    expect(levelChoices()).toEqual(['INFO', 'WARNING', 'SEVERE', 'ERROR', 'FATAL', 'FAILURE'])
    // The restored filter has a checkbox to clear it.
    const search = screen.getByRole('search', { name: 'Filter lines' })
    expect(within(search).getByRole('checkbox', { name: 'SEVERE' })).toBeChecked()
  })

  it('US-8-T-5 AC9 charts the error level the file has, not the most severe BGL level', async () => {
    vi.mocked(getHistogram).mockResolvedValue({
      interval: '1h',
      buckets: [
        { start: '2005-06-03T15:00:00', total: 9, levels: { INFO: 7, SEVERE: 2 }, flagged: 1 },
        { start: '2005-06-03T16:00:00', total: 4, levels: { INFO: 3, SEVERE: 1 }, flagged: 0 },
      ],
    })
    openPage({ upload }, '?chart=line')
    const chart = await screen.findByRole('group', { name: /Log activity over time/ })
    expect(within(chart).getByLabelText('SEVERE lines')).toBeInTheDocument()
    expect(within(chart).queryByLabelText('FAILURE lines')).toBeNull()
    expect(within(chart).getAllByLabelText(/SEVERE 2/)[0]).toBeInTheDocument()
  })

  it('US-8-T-5 AC8 keeps a BGL node selected from the URL', async () => {
    openPage(null, `?block=${encodeURIComponent(NODE)}`)
    expect(await screen.findByRole('button', { name: 'Clear node filter' })).toBeVisible()
    expect(vi.mocked(getLogs).mock.calls[0][0]).toEqual(expect.objectContaining({ block_id: [NODE] }))
  })

  it('US-8-T-5 AC10 calls the scored units nodes and names the format', async () => {
    openPage({ upload })
    expect(await screen.findByRole('heading', { name: 'Unusual nodes' })).toBeVisible()
    expect(screen.getByRole('columnheader', { name: 'Node' })).toBeVisible()
    expect(screen.getByText(/Each BGL node is scored/)).toBeVisible()
    expect(screen.getByText(/Choose a node to show only its lines/)).toBeVisible()
  })

  it('US-8-T-5 AC10 keeps the block wording for an HDFS file', async () => {
    vi.mocked(fetchFlaggedBlocks).mockResolvedValue(new Map([['blk_1', 1]]))
    vi.mocked(getAnomalies).mockResolvedValue({
      total: 1, page: 1, page_size: 10, model: 'lookup-rule-hdfs-v1',
      items: [{ ...bglUnit, block_id: 'blk_1' }],
    })
    openPage({ upload: { ...upload, format: 'hdfs' } })
    expect(await screen.findByRole('heading', { name: 'Unusual blocks' })).toBeVisible()
    expect(screen.getByRole('columnheader', { name: 'Block' })).toBeVisible()
    expect(screen.getByText(/Each HDFS block is scored/)).toBeVisible()
  })
})
