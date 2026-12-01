import type { HistogramInterval } from './api'

export const INTERVAL_LABELS = {
  '1m': '1 minute', '5m': '5 minutes', '15m': '15 minutes',
  '1h': '1 hour', '6h': '6 hours', '1d': '1 day',
} satisfies Record<HistogramInterval, string>

export const INTERVALS = Object.keys(INTERVAL_LABELS) as HistogramInterval[]

export interface ChartSettings {
  kind: 'line' | 'bar'
  interval: HistogramInterval | ''
}

export const DEFAULT_CHART_SETTINGS: ChartSettings = { kind: 'bar', interval: '' }

const STORAGE_KEY = 'logwhisperer.chartSettings'

export function readChartSettings(params: URLSearchParams): Partial<ChartSettings> {
  const kind = params.get('chart')
  const interval = INTERVALS.find((value) => value === params.get('bucket'))
  return {
    kind: kind === 'line' || kind === 'bar' ? kind : undefined,
    interval: params.get('bucket') === 'auto' ? '' : interval,
  }
}

export function writeChartSettings(params: URLSearchParams, settings: Partial<ChartSettings>): void {
  if (settings.kind !== undefined) params.set('chart', settings.kind)
  if (settings.interval !== undefined) params.set('bucket', settings.interval || 'auto')
}

export function readSavedChartSettings(): Partial<ChartSettings> {
  try {
    return readChartSettings(new URLSearchParams(window.localStorage.getItem(STORAGE_KEY) ?? ''))
  } catch {
    return {}
  }
}

export function saveChartSettings(settings: ChartSettings): void {
  const params = new URLSearchParams()
  writeChartSettings(params, settings)
  try {
    window.localStorage.setItem(STORAGE_KEY, params.toString())
  } catch {
    // The URL still preserves the settings when storage is blocked or full.
  }
}
