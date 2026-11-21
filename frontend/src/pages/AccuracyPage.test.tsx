import { fireEvent, render, screen, within } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import App from '../App'
import { formatReportDate, formatScore } from '../accuracy'
import { ApiError, getAccuracy, getHealth, type AccuracyReport } from '../api'
import { accuracyPath, matchAccuracyPath } from '../router'
import AccuracyPage from './AccuracyPage'

vi.mock('../api', async (original) => ({
  ...await original<typeof import('../api')>(),
  getAccuracy: vi.fn(), getHealth: vi.fn(),
}))

// The example report from the task file (AGENTS.md's accuracy report format).
const REPORT: AccuracyReport = {
  generated_at: '2026-11-22T18:00:00Z',
  questions: {
    model: 'claude-haiku-5-5', set: 'questions_v1', total: 30, correct: 24,
    by_answer_type: { count: { total: 12, correct: 11 } },
  },
  detector: {
    model: 'lookup-rule',
    splits: {
      hdfs_v1: { precision: 0.995, recall: 0.985, f1: 0.99 },
      hdfs_v2: { precision: 0.956, recall: 1, f1: 0.978 },
    },
  },
}

beforeEach(() => {
  vi.resetAllMocks()
  window.history.replaceState(null, '', '/')
  vi.mocked(getHealth).mockResolvedValue({ status: 'ok' })
  vi.mocked(getAccuracy).mockResolvedValue(REPORT)
})

describe('Accuracy page', () => {
  it('US-6-T-6 AC4 links to the Accuracy page from the top bar', async () => {
    render(<App />)
    const nav = screen.getByRole('navigation', { name: 'Main' })
    const link = within(nav).getByRole('link', { name: 'Accuracy' })
    expect(link).toHaveAttribute('href', '/accuracy')
    expect(link).not.toHaveAttribute('aria-current')

    fireEvent.click(link)

    expect(window.location.pathname).toBe('/accuracy')
    expect(await screen.findByRole('heading', { level: 1, name: 'Accuracy' })).toBeVisible()
    expect(link).toHaveAttribute('aria-current', 'page')
    expect(getAccuracy).toHaveBeenCalledOnce()
  })

  it('US-6-T-6 AC4 opens the page directly at /accuracy and keeps the other routes', () => {
    expect(accuracyPath()).toBe('/accuracy')
    expect(matchAccuracyPath('/accuracy')).toBe(true)
    expect(matchAccuracyPath('/accuracy/')).toBe(true)
    expect(matchAccuracyPath('/')).toBe(false)
    expect(matchAccuracyPath('/logs/accuracy')).toBe(false)

    window.history.replaceState(null, '', '/accuracy')
    render(<App />)
    expect(screen.getByRole('heading', { level: 1, name: 'Accuracy' })).toBeVisible()
  })

  it('US-6-T-6 AC5 shows question accuracy and the per-answer-type counts', async () => {
    render(<AccuracyPage />)
    expect(screen.getByRole('status')).toHaveTextContent('Loading accuracy…')

    const section = await screen.findByRole('region', { name: 'Question answering' })
    expect(within(section).getByText('80.0% (24 of 30)')).toBeVisible()
    expect(within(section).getByText('Share of evaluation questions answered correctly, checked against verified answers.')).toBeVisible()
    const row = within(section).getByRole('row', { name: /Counts/ })
    expect(row).toHaveTextContent('11 of 12')
    expect(row).toHaveTextContent('91.7%')
    expect(formatScore({ correct: 0, total: 0 })).toBe('—')
  })

  it('US-6-T-6 AC6 shows precision, recall and F1 for each split with three decimals', async () => {
    render(<AccuracyPage />)
    const section = await screen.findByRole('region', { name: 'Anomaly detector' })
    const v1 = within(section).getByRole('row', { name: /hdfs_v1/ })
    expect(within(v1).getAllByRole('cell').map((cell) => cell.textContent)).toEqual(['0.995', '0.985', '0.990'])
    const v2 = within(section).getByRole('row', { name: /hdfs_v2/ })
    expect(within(v2).getAllByRole('cell').map((cell) => cell.textContent)).toEqual(['0.956', '1.000', '0.978'])
    expect(within(section).getByText(/F1 balances missed anomalies against false alarms/)).toBeVisible()
  })

  it('US-6-T-6 AC7 shows both model names and the report date in UTC', async () => {
    render(<AccuracyPage />)
    expect(await screen.findByText('Report from 2026-11-22 18:00 UTC')).toBeVisible()
    expect(within(screen.getByRole('region', { name: 'Question answering' })).getByText('claude-haiku-5-5')).toBeVisible()
    expect(within(screen.getByRole('region', { name: 'Question answering' })).getByText('questions_v1')).toBeVisible()
    expect(within(screen.getByRole('region', { name: 'Anomaly detector' })).getByText('lookup-rule')).toBeVisible()
    expect(formatReportDate('2026-11-22T23:59:59+02:00')).toBe('2026-11-22 21:59 UTC')
    expect(formatReportDate('not a date')).toBe('not a date')
  })

  it('US-6-T-6 AC8 explains how to create a report when there is none yet', async () => {
    vi.mocked(getAccuracy).mockRejectedValue(new ApiError(404, 'No accuracy report yet.'))
    render(<AccuracyPage />)
    expect(await screen.findByText('No accuracy report yet.')).toBeVisible()
    expect(screen.getByText('python -m eval.report')).toBeVisible()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('US-6-T-6 shows other errors with a working Try again button', async () => {
    vi.mocked(getAccuracy)
      .mockRejectedValueOnce(new ApiError(500, "The accuracy report can't be read."))
      .mockResolvedValueOnce(REPORT)
    render(<AccuracyPage />)
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent("The accuracy report can't be read.")

    fireEvent.click(within(alert).getByRole('button', { name: 'Try again' }))

    expect(await screen.findByText('80.0% (24 of 30)')).toBeVisible()
    expect(getAccuracy).toHaveBeenCalledTimes(2)
  })
})
