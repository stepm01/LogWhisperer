/**
 * Typed client for the LogWhisperer backend.
 * Response types follow the HTTP API contract in AGENTS.md exactly.
 */

export const API_URL = (import.meta.env.VITE_API_URL || 'http://localhost:8000').replace(/\/+$/, '')

/** An error from the backend, carrying its `detail` message when it sent one. */
export class ApiError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

function unreachable(): ApiError {
  return new ApiError(0, `Could not reach the server at ${API_URL}.`)
}

/**
 * Reads FastAPI's error body: `{"detail": "..."}`, or for validation errors (422)
 * `{"detail": [{"msg": "...", ...}]}`, where the first message is used.
 */
function errorDetail(body: unknown, status: number): string {
  if (body && typeof body === 'object' && 'detail' in body) {
    const { detail } = body
    // FastAPI's bare 500 says only "Internal Server Error" (e.g. when OpenSearch is down).
    if (status >= 500 && detail === 'Internal Server Error') {
      return 'Something went wrong on the server. Try again in a moment.'
    }
    if (typeof detail === 'string') return detail
    if (Array.isArray(detail) && detail[0] && typeof detail[0].msg === 'string') return `${detail[0].msg}.`
  }
  return `Request failed (${status}).`
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${API_URL}${path}`, init)
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw unreachable()
  }

  if (!response.ok) {
    let body: unknown = null
    try {
      body = await response.json()
    } catch {
      // Not JSON; fall back to the generic message.
    }
    throw new ApiError(response.status, errorDetail(body, response.status))
  }

  return (await response.json()) as T
}

export interface HealthResponse {
  status: 'ok'
}

/** GET /api/health */
export function getHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return request<HealthResponse>('/api/health', { signal })
}

export interface UploadResponse {
  file_id: string
  filename: string
  format: 'hdfs' | 'bgl' | 'unknown'
  lines_total: number
  lines_parsed: number
  lines_unparsed: number
}

export interface UploadOptions {
  /** Called with the fraction of the file sent so far, from 0 to 1. */
  onProgress?: (fraction: number) => void
  signal?: AbortSignal
}

/**
 * POST /api/logs/upload
 *
 * Uses XMLHttpRequest rather than fetch because fetch can't report upload progress.
 */
export function uploadLog(file: File, options: UploadOptions = {}): Promise<UploadResponse> {
  const { onProgress, signal } = options
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open('POST', `${API_URL}/api/logs/upload`)
    xhr.responseType = 'json'

    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) onProgress?.(event.loaded / event.total)
    }
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) resolve(xhr.response as UploadResponse)
      else reject(new ApiError(xhr.status, errorDetail(xhr.response, xhr.status)))
    }
    xhr.onerror = () => reject(unreachable())
    xhr.onabort = () => reject(new DOMException('Upload cancelled.', 'AbortError'))

    if (signal?.aborted) return reject(new DOMException('Upload cancelled.', 'AbortError'))
    signal?.addEventListener('abort', () => xhr.abort(), { once: true })

    const form = new FormData()
    form.append('file', file)
    xhr.send(form)
  })
}

/** One stored log line (LogLine in AGENTS.md). Unparsed lines only have line_no and raw. */
export interface LogLine {
  file_id: string
  line_no: number
  /** ISO 8601 date-time without a time zone, in UTC, e.g. "2008-11-09T20:35:18". */
  timestamp: string | null
  pid: number | null
  level: string | null
  component: string | null
  message: string | null
  raw: string
  parsed: boolean
  block_ids: string[]
}

export interface LogsResponse {
  total: number
  page: number
  page_size: number
  items: LogLine[]
}

export type AskStatus = 'answered' | 'no_match' | 'unsupported'

/** POST /api/ask response. Evidence is capped at 20 stored log lines by the backend. */
export interface AskResponse {
  status: AskStatus
  answer: string
  query: Record<string, unknown> | null
  lines: LogLine[]
  model: string
  took_ms: number
}

/**
 * True while POST /api/ask (#69) isn't merged: answers come from a typed local
 * fixture instead. Set `VITE_MOCK_ASK=true` in `.env` (see `.env.example`).
 */
export const MOCK_ASK = import.meta.env.VITE_MOCK_ASK === 'true'

/** POST /api/ask: ask one plain-English question about an uploaded file. */
export async function askQuestion(fileId: string, question: string, signal?: AbortSignal): Promise<AskResponse> {
  if (MOCK_ASK) {
    const { mockAsk } = await import('./mocks/mockAsk')
    return mockAsk(fileId, question, signal)
  }
  return request<AskResponse>('/api/ask', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ file_id: fileId, question }),
    signal,
  })
}

export interface LogsQuery {
  file_id: string
  /** 1-based; the backend defaults to 1. */
  page?: number
  /** 1 to 200; the backend defaults to 50. */
  page_size?: number
  /** Full-text search over message and raw. */
  q?: string
  /** Any of these levels, e.g. ["WARN", "ERROR"]. */
  level?: string[]
  /** ISO 8601 date-times (UTC), both inclusive. */
  start?: string
  end?: string
  /** Lines mentioning any of these blocks; serialized as repeated block_id values. */
  block_id?: string[]
}

/** Shared filters for the table and timeline. */
function logFilterParams(query: HistogramQuery): URLSearchParams {
  const params = new URLSearchParams({ file_id: query.file_id })
  if (query.q) params.set('q', query.q)
  for (const level of query.level ?? []) params.append('level', level)
  if (query.start) params.set('start', query.start)
  if (query.end) params.set('end', query.end)
  for (const blockId of query.block_id ?? []) params.append('block_id', blockId)
  return params
}

/** GET /api/logs: one page of a file's lines, sorted by line_no. Filters combine with AND. */
export function getLogs(query: LogsQuery, signal?: AbortSignal): Promise<LogsResponse> {
  const params = logFilterParams(query)
  if (query.page !== undefined) params.set('page', String(query.page))
  if (query.page_size !== undefined) params.set('page_size', String(query.page_size))
  return request<LogsResponse>(`/api/logs?${params}`, { signal })
}

export type HistogramInterval = '1m' | '5m' | '15m' | '1h' | '6h' | '1d'

export interface HistogramBucket {
  /** UTC bucket start, as an ISO 8601 date-time. */
  start: string
  total: number
  levels: Record<string, number>
  /** Proposed in #143. Absence means unavailable on the current backend. */
  flagged?: number
}

export interface HistogramResponse {
  interval: HistogramInterval
  buckets: HistogramBucket[]
}

export type HistogramQuery = Omit<LogsQuery, 'page' | 'page_size'> & { interval?: HistogramInterval }

/** Explicit sample data for #99 while #143's flagged-count contract is pending. */
export const MOCK_HISTOGRAM = import.meta.env.VITE_MOCK_HISTOGRAM === 'true'

/** GET /api/logs/histogram: all matching time buckets, independent of pagination. */
export async function getHistogram(query: HistogramQuery, signal?: AbortSignal): Promise<HistogramResponse> {
  if (MOCK_HISTOGRAM) {
    const { mockHistogram } = await import('./mocks/mockHistogram')
    return mockHistogram(query, signal)
  }
  const params = logFilterParams(query)
  if (query.interval) params.set('interval', query.interval)
  return request<HistogramResponse>(`/api/logs/histogram?${params}`, { signal })
}

/** One scored block from GET /api/anomalies (proposed in #63). Higher scores are more unusual. */
export interface AnomalyBlock {
  block_id: string
  score: number
  flagged: boolean
  first_line: number
  last_line: number
  line_count: number
  first_timestamp?: string | null
  last_timestamp?: string | null
}

export interface AnomaliesResponse {
  total: number
  page: number
  page_size: number
  /** Name of the model that scored the blocks. */
  model: string
  /** Sorted by score, most unusual first. */
  items: AnomalyBlock[]
}

export interface AnomaliesQuery {
  file_id: string
  flagged_only?: boolean
  page?: number
  page_size?: number
}

/**
 * True while GET /api/anomalies (#63) isn't merged: answers come from sample data in
 * `src/mocks/` instead. Set `VITE_MOCK_ANOMALIES=true` in `.env` (see `.env.example`).
 */
export const MOCK_ANOMALIES = import.meta.env.VITE_MOCK_ANOMALIES === 'true'

/** GET /api/anomalies: one page of a file's scored blocks, most unusual first. */
export async function getAnomalies(query: AnomaliesQuery, signal?: AbortSignal): Promise<AnomaliesResponse> {
  if (MOCK_ANOMALIES) {
    const { mockAnomalies } = await import('./mocks/mockAnomalies')
    return mockAnomalies(query, signal)
  }
  const params = new URLSearchParams({ file_id: query.file_id })
  if (query.flagged_only !== undefined) params.set('flagged_only', String(query.flagged_only))
  if (query.page !== undefined) params.set('page', String(query.page))
  if (query.page_size !== undefined) params.set('page_size', String(query.page_size))
  return request<AnomaliesResponse>(`/api/anomalies?${params}`, { signal })
}

/** Correct answers out of all questions, overall or for one answer type. */
export interface AccuracyScore {
  total: number
  correct: number
}

/** Precision, recall and F1 of the anomaly detector on one test split. */
export interface DetectorScore {
  precision: number
  recall: number
  f1: number
}

/** `eval/results/latest_report.json`, written by `python -m eval.report` (AGENTS.md). */
export interface AccuracyReport {
  generated_at: string
  questions: AccuracyScore & {
    model: string
    set: string
    by_answer_type: Record<string, AccuracyScore>
  }
  detector: {
    model: string
    splits: Record<string, DetectorScore>
  }
}

/** GET /api/accuracy: the latest accuracy report; a 404 ApiError before one exists. */
export function getAccuracy(signal?: AbortSignal): Promise<AccuracyReport> {
  return request<AccuracyReport>('/api/accuracy', { signal })
}

export interface BlockSummary {
  status: 'summarized' | 'insufficient_evidence'
  sentences: { text: string; line_nos: number[] }[]
  model: string
  took_ms: number
}

export function getBlockSummary(fileId: string, blockId: string, signal?: AbortSignal): Promise<BlockSummary> {
  const query = new URLSearchParams({ file_id: fileId })
  return request<BlockSummary>(`/api/anomalies/${encodeURIComponent(blockId)}/summary?${query}`, { signal })
}
