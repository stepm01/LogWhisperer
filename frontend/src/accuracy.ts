import type { AccuracyScore } from './api'

/** "80.0% (24 of 30)"; a dash when there are no questions. */
export function formatScore({ correct, total }: AccuracyScore): string {
  if (!total) return '—'
  return `${(correct / total * 100).toFixed(1)}% (${correct} of ${total})`
}

/** "2026-11-22T18:00:00Z" → "2026-11-22 18:00 UTC"; anything unparseable is shown as given. */
export function formatReportDate(value: string): string {
  const time = new Date(value)
  if (Number.isNaN(time.getTime())) return value
  const iso = time.toISOString()
  return `${iso.slice(0, 10)} ${iso.slice(11, 16)} UTC`
}
