import { act, fireEvent, render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { getHistogram, type HistogramResponse } from '../api'
import LogTimeline from './LogTimeline'
import TimelineChart from './TimelineChart'

vi.mock('../api', async (original) => ({ ...await original<typeof import('../api')>(), getHistogram: vi.fn(), MOCK_HISTOGRAM: false }))

const get = vi.mocked(getHistogram)
beforeEach(() => get.mockReset())

const data: HistogramResponse = {
  interval: '15m',
  buckets: [
    { start: '2008-11-09T20:30:00', total: 10, levels: { INFO: 7, WARN: 2, ERROR: 1 }, flagged: 3 },
    { start: '2008-11-09T20:45:00', total: 0, levels: {}, flagged: 1 },
    { start: '2008-11-09T21:00:00', total: 5, levels: { INFO: 5 }, flagged: 0 },
  ],
}
const hourly: HistogramResponse = { ...data, interval: '1h' }

function deferred() {
  let resolve!: (value: HistogramResponse) => void
  const promise = new Promise<HistogramResponse>((yes) => { resolve = yes })
  return { promise, resolve }
}

const chart = () => screen.getByRole('group', { name: /Log activity over time/ })
const bucketSize = () => screen.getByRole('combobox', { name: 'Bucket size' })
const chartType = () => screen.getByRole('combobox', { name: 'Chart' })

describe('Timeline chart settings', () => {
  it('US-9-T-2 AC1 shows labelled Bucket size and Chart controls defaulting to Auto and Lines', async () => {
    get.mockResolvedValue(data)
    render(<LogTimeline query={{ file_id: 'f' }} />)
    await screen.findByRole('group', { name: /Log activity over time/ })
    expect(bucketSize()).toHaveValue('')
    expect(bucketSize()).toHaveDisplayValue('Auto')
    expect(Array.from(bucketSize().querySelectorAll('option')).map((o) => o.textContent)).toEqual([
      'Auto', '1 minute', '5 minutes', '15 minutes', '1 hour', '6 hours', '1 day',
    ])
    expect(chartType()).toHaveValue('line')
    expect(Array.from(chartType().querySelectorAll('option')).map((o) => o.textContent)).toEqual(['Lines', 'Bars'])
  })

  it('US-9-T-2 AC2 sends no interval for Auto and the chosen interval otherwise, showing the returned one', async () => {
    get.mockResolvedValueOnce(data).mockResolvedValueOnce(hourly)
    render(<LogTimeline query={{ file_id: 'f' }} />)
    await screen.findByText('Per 15 minutes · UTC')
    expect(get.mock.calls[0][0]).toEqual({ file_id: 'f' })
    fireEvent.change(bucketSize(), { target: { value: '1h' } })
    await screen.findByText('Per 1 hour · UTC')
    expect(get).toHaveBeenCalledTimes(2)
    expect(get.mock.calls[1][0]).toEqual({ file_id: 'f', interval: '1h' })
  })

  it('US-9-T-2 AC3 keeps filters and range in the request and ignores the previous setting\'s late response', async () => {
    const old = deferred()
    get.mockReturnValueOnce(old.promise).mockResolvedValueOnce(hourly)
    const query = { file_id: 'f', q: 'error', level: ['WARN'], start: '2008-11-09T20:30:00', end: '2008-11-09T21:59:00' }
    render(<LogTimeline query={query} range={{ start: query.start, end: query.end }} />)
    fireEvent.change(bucketSize(), { target: { value: '1h' } })
    expect(get.mock.calls[1][0]).toEqual({ ...query, interval: '1h' })
    expect(get.mock.calls[0][1]!.aborted).toBe(true)
    await screen.findByText('Per 1 hour · UTC')
    await act(async () => old.resolve({ ...data, interval: '1m' }))
    expect(screen.getByText('Per 1 hour · UTC')).toBeVisible()
    expect(screen.queryByText('Per 1 minute · UTC')).not.toBeInTheDocument()
    expect(screen.getByText(/Selected range: 2008-11-09 20:30:00/)).toBeVisible()
  })

  it('US-9-T-2 AC4 draws one bar per series for every bucket on the same scale as the lines', () => {
    const { container, rerender } = render(<TimelineChart data={data} kind="bar" />)
    expect(container.querySelectorAll('polyline')).toHaveLength(0)
    const heights = (label: string) => Array.from(screen.getByLabelText(`${label} bars`).querySelectorAll('rect'))
      .map((rect) => Number(rect.getAttribute('height')))
    // Same scale as the lines: total 10 reaches y = 48 from the zero line at y = 216.
    expect(heights('Total')).toEqual([168, 0, 84])
    expect(heights('WARN').map((h) => +h.toFixed(1))).toEqual([33.6, 0, 0])
    expect(heights('ERROR').map((h) => +h.toFixed(1))).toEqual([16.8, 0, 0])
    expect(container.querySelectorAll('rect.timeline-bar')).toHaveLength(9)
    expect(container.innerHTML).not.toMatch(/NaN|Infinity/)
    rerender(<TimelineChart data={data} kind="line" />)
    expect(container.querySelectorAll('rect.timeline-bar')).toHaveLength(0)
    expect(screen.getByLabelText('Total lines')).toHaveAttribute('points', '52,48 414,216 776,132')
  })

  it('US-9-T-2 AC5 switching to bars makes no request and keeps the range, markers and details', async () => {
    get.mockResolvedValue(data)
    const range = { start: '2008-11-09T20:30:00', end: '2008-11-09T20:44:59' }
    const { container } = render(<LogTimeline query={{ file_id: 'f', ...range }} range={range} onSelectRange={() => {}} />)
    await screen.findByRole('group', { name: /Log activity over time/ })
    fireEvent.change(chartType(), { target: { value: 'bar' } })
    expect(get).toHaveBeenCalledTimes(1)
    expect(chart()).toBeVisible()
    expect(container.querySelectorAll('rect.timeline-bar')).toHaveLength(9)
    expect(screen.getByLabelText('Applied time range')).toBeInTheDocument()
    expect(screen.getByLabelText('3 flagged blocks at 2008-11-09 20:30:00 UTC')).toBeInTheDocument()
    fireEvent.focus(screen.getAllByRole('img')[0])
    expect(screen.getByText(/Total 10 · WARN 2 · ERROR 1 · 3 flagged blocks/, { selector: '.timeline-details' })).toBeVisible()
    fireEvent.change(chartType(), { target: { value: 'line' } })
    expect(get).toHaveBeenCalledTimes(1)
    expect(screen.getByLabelText('Total lines')).toBeInTheDocument()
  })

  it('US-9-T-2 AC6 keeps both settings when the page filters change', async () => {
    get.mockResolvedValue(hourly)
    const { container, rerender } = render(<LogTimeline query={{ file_id: 'f' }} />)
    await screen.findByRole('group', { name: /Log activity over time/ })
    fireEvent.change(bucketSize(), { target: { value: '1h' } })
    fireEvent.change(chartType(), { target: { value: 'bar' } })
    rerender(<LogTimeline query={{ file_id: 'f', level: ['ERROR'] }} />)
    expect(bucketSize()).toHaveValue('1h')
    expect(chartType()).toHaveValue('bar')
    expect(get.mock.lastCall![0]).toEqual({ file_id: 'f', level: ['ERROR'], interval: '1h' })
    await screen.findByRole('group', { name: /Log activity over time/ })
    expect(container.querySelectorAll('rect.timeline-bar').length).toBeGreaterThan(0)
  })
})

describe('Timeline bars at the edges', () => {
  it('US-9-T-2 AC4 keeps the first and last buckets\' bars inside the plot', () => {
    const { container } = render(<TimelineChart data={data} kind="bar" />)
    const rects = Array.from(container.querySelectorAll('rect.timeline-bar'))
    const lefts = rects.map((rect) => Number(rect.getAttribute('x')))
    const rights = rects.map((rect) => Number(rect.getAttribute('x')) + Number(rect.getAttribute('width')))
    expect(Math.min(...lefts)).toBeGreaterThanOrEqual(52)
    expect(Math.max(...rights)).toBeLessThanOrEqual(776 + 1e-9)
  })

  it('US-9-T-2 AC4 never overlaps bar groups, even with 1,000 one-minute buckets and three series', () => {
    const dense: HistogramResponse = {
      interval: '1m',
      buckets: Array.from({ length: 1000 }, (_, i) => ({
        start: new Date(Date.UTC(2008, 10, 9, 20, i)).toISOString().slice(0, 19),
        total: 10, levels: { INFO: 7, WARN: 2, ERROR: 1 }, flagged: 0,
      })),
    }
    const { container } = render(<TimelineChart data={dense} kind="bar" />)
    const bySeries = ['Total', 'WARN', 'ERROR'].map((label) => Array.from(screen.getByLabelText(`${label} bars`).querySelectorAll('rect'))
      .map((rect) => [Number(rect.getAttribute('x')), Number(rect.getAttribute('x')) + Number(rect.getAttribute('width'))]))
    bySeries.forEach((bars) => expect(bars).toHaveLength(1000))
    // One group per bucket: from its first series' left edge to its last series' right edge.
    const groups = bySeries[0].map((_, i) => [Math.min(...bySeries.map((bars) => bars[i][0])), Math.max(...bySeries.map((bars) => bars[i][1]))])
    expect(groups[0][0]).toBeGreaterThanOrEqual(52)
    expect(groups[groups.length - 1][1]).toBeLessThanOrEqual(776 + 1e-9)
    groups.slice(1).forEach(([start], i) => expect(start).toBeGreaterThan(groups[i][1]))
    expect(container.innerHTML).not.toMatch(/NaN|Infinity/)
  })
})

describe('Flagged-blocks strip', () => {
  const many: HistogramResponse = {
    interval: '1m',
    buckets: Array.from({ length: 150 }, (_, i) => ({
      start: new Date(Date.UTC(2008, 10, 9, 20, i)).toISOString().slice(0, 19),
      total: 10, levels: { INFO: 10 }, flagged: i % 3 === 0 ? (i % 30) + 1 : 0,
    })),
  }

  it('US-9-T-2 keeps US-5-T-3\'s numbered diamonds when every bucket has room for them', () => {
    const { container } = render(<TimelineChart data={data} />)
    expect(container.querySelectorAll('g.timeline-flag path')).toHaveLength(2)
    expect(container.querySelectorAll('rect.timeline-flag')).toHaveLength(0)
    expect(screen.getByLabelText('3 flagged blocks at 2008-11-09 20:30:00 UTC')).toHaveTextContent('3')
    expect(screen.getByLabelText('1 flagged block at 2008-11-09 20:45:00 UTC')).toHaveTextContent('1')
    expect(screen.getByText('Flagged blocks', { selector: '.timeline-legend li' })).toBeVisible()
    expect(chart()).toHaveAccessibleName(/Diamonds label flagged block counts/)
  })

  it('US-9-T-2 draws a strip cell per flagged bucket on a crowded chart, darker for more, with no numbers', () => {
    const { container } = render(<TimelineChart data={many} />)
    expect(container.querySelectorAll('rect.timeline-flag')).toHaveLength(50)
    expect(container.querySelectorAll('g.timeline-flag')).toHaveLength(0)
    const opacity = (label: string) => Number(screen.getByLabelText(label).getAttribute('opacity'))
    expect(opacity('28 flagged blocks at 2008-11-09 20:27:00 UTC')).toBeCloseTo(1)
    expect(opacity('1 flagged block at 2008-11-09 20:00:00 UTC')).toBeCloseTo(0.3 + 0.7 / 28)
    expect(container.querySelectorAll('.timeline-flag text')).toHaveLength(0)
    expect(screen.getByText('Flagged blocks (darker = more)')).toBeVisible()
    expect(chart()).toHaveAccessibleName(/darker means more/)
  })

  it('US-9-T-2 AC4 shows filled legend swatches for bars and line swatches for lines', () => {
    const { container, rerender } = render(<TimelineChart data={data} kind="bar" />)
    expect(container.querySelectorAll('.timeline-legend svg rect')).toHaveLength(3)
    expect(container.querySelectorAll('.timeline-legend svg line')).toHaveLength(0)
    expect(chart()).toHaveAccessibleName(/Counts per bucket, starting at zero, drawn as bars/)
    rerender(<TimelineChart data={data} kind="line" />)
    expect(container.querySelectorAll('.timeline-legend svg line')).toHaveLength(3)
    expect(container.querySelectorAll('.timeline-legend svg rect')).toHaveLength(0)
  })

  it('US-9-T-2 keeps 150 buckets of strip cells inside the plot without overlapping', () => {
    const { container } = render(<TimelineChart data={many} kind="bar" />)
    const cells = Array.from(container.querySelectorAll('rect.timeline-flag'))
      .map((cell) => [Number(cell.getAttribute('x')), Number(cell.getAttribute('x')) + Number(cell.getAttribute('width'))])
      .sort((a, b) => a[0] - b[0])
    expect(cells).toHaveLength(50)
    expect(cells[0][0]).toBeGreaterThanOrEqual(52)
    expect(cells[cells.length - 1][1]).toBeLessThanOrEqual(776 + 1e-9)
    cells.slice(1).forEach(([left], i) => expect(left).toBeGreaterThanOrEqual(cells[i][1] - 1e-9))
    expect(container.innerHTML).not.toMatch(/NaN|Infinity/)
  })
})
