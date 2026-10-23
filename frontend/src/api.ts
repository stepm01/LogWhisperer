/**
 * Typed client for the LogWhisperer backend.
 * Response types follow the HTTP API contract in AGENTS.md exactly.
 */

import { mockGetLogs, mockUploadLog } from './mocks'

export const API_URL = (import.meta.env.VITE_API_URL || 'http://localhost:8000').replace(/\/+$/, '')

/**
 * POST /api/logs/upload isn't merged yet (#25), so uploads use a mock with the
 * same responses. Set this to false once the real endpoint is on main.
 */
const USE_MOCK_UPLOAD = true

/**
 * GET /api/logs isn't merged yet (#28), so the log table reads lines the mock
 * upload kept in memory. Set this to false once the real endpoint is on main.
 * Switch both mocks off together: real logs can't find mock-uploaded files.
 */
const USE_MOCK_LOGS = true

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
  if (USE_MOCK_UPLOAD) return mockUploadLog(file, options)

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
}

/** GET /api/logs: one page of a file's lines, sorted by line_no. Filters combine with AND. */
export function getLogs(query: LogsQuery, signal?: AbortSignal): Promise<LogsResponse> {
  if (USE_MOCK_LOGS) return mockGetLogs(query, signal)

  const params = new URLSearchParams({ file_id: query.file_id })
  if (query.page !== undefined) params.set('page', String(query.page))
  if (query.page_size !== undefined) params.set('page_size', String(query.page_size))
  if (query.q) params.set('q', query.q)
  for (const level of query.level ?? []) params.append('level', level)
  if (query.start) params.set('start', query.start)
  if (query.end) params.set('end', query.end)
  return request<LogsResponse>(`/api/logs?${params}`, { signal })
}
