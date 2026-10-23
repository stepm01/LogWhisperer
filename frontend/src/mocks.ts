/**
 * Stand-ins for backend endpoints that aren't merged yet. Each returns exactly
 * what the AGENTS.md contract says the real endpoint returns, so swapping in
 * the real call changes nothing else. Delete each mock once its endpoint lands.
 *
 * Mock-uploaded files live in memory only, so reloading the page forgets them
 * (the logs mock then answers like an unknown file_id: total 0).
 */

import { ApiError, type LogLine, type LogsQuery, type LogsResponse, type UploadOptions, type UploadResponse } from './api'
import { checkLogFile } from './files'

/** Same pattern as backend/app/parsing/hdfs.py: `yyMMdd HHmmss pid LEVEL component: message`. */
const HDFS_LINE = /^(\d{6})\s+(\d{6})\s+(\d+)\s+([A-Za-z]+)\s+([^:\s]+):(?:[ \t](.*))?$/
const BLOCK_ID = /blk_-?\d+/g

/** Lines of each mock-uploaded file, by file_id. */
const files = new Map<string, LogLine[]>()

function wait(ms: number, signal?: AbortSignal, reason = 'Request cancelled.'): Promise<void> {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(resolve, ms)
    signal?.addEventListener(
      'abort',
      () => {
        clearTimeout(timer)
        reject(new DOMException(reason, 'AbortError'))
      },
      { once: true },
    )
  })
}

/** `081109`, `203615` -> `2008-11-09T20:36:15`, or null if it isn't a real date. */
function toTimestamp(date: string, time: string): string | null {
  const [yy, mm, dd] = [date.slice(0, 2), date.slice(2, 4), date.slice(4, 6)]
  const [hh, mi, ss] = [time.slice(0, 2), time.slice(2, 4), time.slice(4, 6)]
  const iso = `20${yy}-${mm}-${dd}T${hh}:${mi}:${ss}`
  const check = new Date(`${iso}Z`)
  return !Number.isNaN(check.getTime()) && check.toISOString().startsWith(iso) ? iso : null
}

/** Mirrors parse_line() in backend/app/parsing/hdfs.py. */
function parseLine(fileId: string, raw: string, lineNo: number): LogLine {
  const match = HDFS_LINE.exec(raw)
  const timestamp = match ? toTimestamp(match[1], match[2]) : null
  if (!match || !timestamp) {
    return {
      file_id: fileId,
      line_no: lineNo,
      timestamp: null,
      pid: null,
      level: null,
      component: null,
      message: null,
      raw,
      parsed: false,
      block_ids: [],
    }
  }
  const message = match[6] ?? ''
  return {
    file_id: fileId,
    line_no: lineNo,
    timestamp,
    pid: Number(match[3]),
    level: match[4].toUpperCase(),
    component: match[5],
    message,
    raw,
    parsed: true,
    block_ids: message.match(BLOCK_ID) ?? [],
  }
}

/** Mock of POST /api/logs/upload (#25). Parses lines the way the real parser does. */
export async function mockUploadLog(file: File, { onProgress, signal }: UploadOptions): Promise<UploadResponse> {
  const problem = checkLogFile(file)
  if (problem) throw new ApiError(problem.status, problem.message)

  // Pretend to send the file, about one second in total.
  for (let step = 1; step <= 10; step++) {
    await wait(100, signal, 'Upload cancelled.')
    onProgress?.(step / 10)
  }

  const fileId = crypto.randomUUID().replaceAll('-', '')
  const rawLines = (await file.text()).split(/\r?\n/)
  if (rawLines.at(-1) === '') rawLines.pop()
  const lines = rawLines.map((raw, index) => parseLine(fileId, raw, index + 1))
  const parsed = lines.filter((line) => line.parsed).length

  await wait(300, signal, 'Upload cancelled.')
  files.set(fileId, lines)
  return {
    file_id: fileId,
    filename: file.name,
    lines_total: lines.length,
    lines_parsed: parsed,
    lines_unparsed: lines.length - parsed,
  }
}

const ISO_DATE_TIME = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2})?$/

/** `2008-11-09T20:30` -> `2008-11-09T20:30:00`, so it compares correctly with stored timestamps. */
function withSeconds(value: string): string {
  return value.length === 16 ? `${value}:00` : value
}

/**
 * Applies the filters from #32. The real search matches whole words through
 * OpenSearch; this mock matches any case-insensitive substring, which is close
 * enough to try the page. Lines without a timestamp or level never match a
 * time or level filter, as in OpenSearch.
 */
function matches(line: LogLine, query: LogsQuery): boolean {
  if (query.q) {
    const needle = query.q.toLowerCase()
    const inMessage = line.message?.toLowerCase().includes(needle) ?? false
    if (!inMessage && !line.raw.toLowerCase().includes(needle)) return false
  }
  if (query.level?.length && !(line.level && query.level.includes(line.level))) return false
  if (query.start && !(line.timestamp && line.timestamp >= withSeconds(query.start))) return false
  if (query.end && !(line.timestamp && line.timestamp <= withSeconds(query.end))) return false
  return true
}

/** Mock of GET /api/logs (#28, filters #32). Validates input like the real endpoint. */
export async function mockGetLogs(query: LogsQuery, signal?: AbortSignal): Promise<LogsResponse> {
  const page = query.page ?? 1
  const pageSize = query.page_size ?? 50
  if (!Number.isInteger(page) || page < 1) throw new ApiError(422, 'page must be 1 or more.')
  if (!Number.isInteger(pageSize) || pageSize < 1 || pageSize > 200) {
    throw new ApiError(422, 'page_size must be between 1 and 200.')
  }

  for (const key of ['start', 'end'] as const) {
    const value = query[key]
    if (value && !ISO_DATE_TIME.test(value)) throw new ApiError(400, `${key} must be an ISO 8601 date-time.`)
  }

  await wait(120, signal)
  const all = files.get(query.file_id) ?? []
  const lines = query.q || query.level?.length || query.start || query.end ? all.filter((line) => matches(line, query)) : all
  const start = (page - 1) * pageSize
  return { total: lines.length, page, page_size: pageSize, items: lines.slice(start, start + pageSize) }
}
