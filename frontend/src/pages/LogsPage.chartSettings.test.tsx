import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { fetchFlaggedBlocks } from '../anomalies'
import { getAnomalies, getHistogram, getLogs } from '../api'
import { SAMPLE_HISTOGRAM } from '../mocks/mockHistogram'
import LogsPage from './LogsPage'

vi.mock('../api', async (original) => ({
  ...await original<typeof import('../api')>(),
  getLogs: vi.fn(), getHistogram: vi.fn(), getAnomalies: vi.fn(), MOCK_HISTOGRAM: false,
}))
vi.mock('../anomalies', async (original) => ({
  ...await original<typeof import('../anomalies')>(), fetchFlaggedBlocks: vi.fn(),
}))

const storageKey = 'logwhisperer.chartSettings'
const chart = () => screen.getByRole('combobox', { name: 'Chart' })
const bucket = () => screen.getByRole('combobox', { name: 'Bucket size' })
const search = () => new URLSearchParams(window.location.search)

async function openFile(fileId = 'first', query = '') {
  cleanup()
  window.history.replaceState(null, '', `/logs/${fileId}${query}`)
  render(<LogsPage fileId={fileId} />)
  await screen.findByRole('group', { name: /Log activity over time/ })
}

beforeEach(() => {
  vi.clearAllMocks()
  localStorage.clear()
  vi.mocked(fetchFlaggedBlocks).mockResolvedValue(new Map())
  vi.mocked(getAnomalies).mockResolvedValue({ total: 0, page: 1, page_size: 10, model: '', items: [] })
  vi.mocked(getLogs).mockResolvedValue({ total: 0, page: 1, page_size: 50, items: [] })
  vi.mocked(getHistogram).mockResolvedValue(SAMPLE_HISTOGRAM)
})

afterEach(() => {
  vi.restoreAllMocks()
  localStorage.clear()
})

it('US-9-T-3 AC1 restores shared chart choices and keeps chart changes out of the table request', async () => {
  await openFile('first', '?q=packet')
  expect(search().get('chart')).toBe('bar')
  expect(search().get('bucket')).toBe('auto')
  vi.mocked(getLogs).mockClear()
  vi.mocked(getHistogram).mockClear()
  fireEvent.change(chart(), { target: { value: 'line' } })
  expect(getHistogram).not.toHaveBeenCalled()
  fireEvent.change(bucket(), { target: { value: '1h' } })
  expect(search().get('chart')).toBe('line')
  expect(search().get('bucket')).toBe('1h')
  expect(search().get('q')).toBe('packet')
  expect(getLogs).not.toHaveBeenCalled()

  const shared = window.location.search
  localStorage.setItem(storageKey, 'chart=bar&bucket=6h')
  await openFile('first', shared)
  expect(chart()).toHaveValue('line')
  expect(bucket()).toHaveValue('1h')
  expect(getHistogram).toHaveBeenLastCalledWith(
    expect.objectContaining({ file_id: 'first', interval: '1h', q: 'packet' }), expect.any(AbortSignal),
  )
})

it('US-9-T-3 AC2 restores the last choices and writes a shareable URL on another file', async () => {
  await openFile()
  fireEvent.change(chart(), { target: { value: 'line' } })
  fireEvent.change(bucket(), { target: { value: '15m' } })

  await openFile('second')
  expect(chart()).toHaveValue('line')
  expect(bucket()).toHaveValue('15m')
  expect(search().get('chart')).toBe('line')
  expect(search().get('bucket')).toBe('15m')
  expect(getHistogram).toHaveBeenLastCalledWith(
    expect.objectContaining({ file_id: 'second', interval: '15m' }), expect.any(AbortSignal),
  )
})

it('US-9-T-3 AC3 resets the URL and future files to Bars and Auto while preserving filters and range', async () => {
  localStorage.setItem(storageKey, 'chart=line&bucket=6h')
  await openFile('first', '?q=packet&level=WARN&start=2008-11-09T20%3A30&end=2008-11-09T21%3A00')
  expect(chart()).toHaveValue('line')
  expect(bucket()).toHaveValue('6h')
  fireEvent.click(screen.getByRole('button', { name: 'Reset chart' }))
  await screen.findByRole('group', { name: /Log activity over time/ })
  expect(chart()).toHaveValue('bar')
  expect(bucket()).toHaveValue('')
  expect(search().get('chart')).toBe('bar')
  expect(search().get('bucket')).toBe('auto')
  expect(search().get('q')).toBe('packet')
  expect(search().getAll('level')).toEqual(['WARN'])
  expect(search().get('start')).toBe('2008-11-09T20:30')
  expect(search().get('end')).toBe('2008-11-09T21:00')
  expect(vi.mocked(getHistogram).mock.lastCall?.[0]).not.toHaveProperty('interval')

  await openFile('second')
  expect(chart()).toHaveValue('bar')
  expect(bucket()).toHaveValue('')
})

it('US-9-T-3 AC4 falls back independently for invalid URL and stored values', async () => {
  localStorage.setItem(storageKey, 'chart=line&bucket=invalid')
  await openFile('first', '?chart=invalid&bucket=invalid')
  expect(chart()).toHaveValue('line')
  expect(bucket()).toHaveValue('')
})

it('US-9-T-3 AC4 keeps controls and shared URLs working when storage throws', async () => {
  const fail = () => { throw new DOMException('Storage disabled', 'SecurityError') }
  vi.spyOn(Storage.prototype, 'getItem').mockImplementation(fail)
  vi.spyOn(Storage.prototype, 'setItem').mockImplementation(fail)
  await openFile()
  expect(chart()).toHaveValue('bar')
  expect(bucket()).toHaveValue('')
  fireEvent.change(bucket(), { target: { value: '5m' } })
  expect(search().get('bucket')).toBe('5m')
  await waitFor(() => expect(getHistogram).toHaveBeenLastCalledWith(
    expect.objectContaining({ interval: '5m' }), expect.any(AbortSignal),
  ))
  await openFile('first', window.location.search)
  expect(bucket()).toHaveValue('5m')
})
