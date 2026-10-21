/**
 * Stand-ins for backend endpoints that aren't merged yet. Each returns exactly
 * what the AGENTS.md contract says the real endpoint returns, so swapping in
 * the real call changes nothing else. Delete each mock once its endpoint lands.
 */

import { ApiError, type UploadOptions, type UploadResponse } from './api'
import { checkLogFile } from './files'

/** Matches `yyMMdd HHmmss pid LEVEL component: message` from AGENTS.md. */
const HDFS_LINE = /^\d{6} \d{6} \d+ [A-Z]+ \S+: /

function wait(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(resolve, ms)
    signal?.addEventListener(
      'abort',
      () => {
        clearTimeout(timer)
        reject(new DOMException('Upload cancelled.', 'AbortError'))
      },
      { once: true },
    )
  })
}

/** Mock of POST /api/logs/upload (#25). Counts lines the way the real parser would. */
export async function mockUploadLog(file: File, { onProgress, signal }: UploadOptions): Promise<UploadResponse> {
  const problem = checkLogFile(file)
  if (problem) throw new ApiError(problem.status, problem.message)

  // Pretend to send the file, about one second in total.
  for (let step = 1; step <= 10; step++) {
    await wait(100, signal)
    onProgress?.(step / 10)
  }

  const lines = (await file.text()).split(/\r?\n/)
  if (lines.at(-1) === '') lines.pop()
  const parsed = lines.filter((line) => HDFS_LINE.test(line)).length

  await wait(300, signal)
  return {
    file_id: crypto.randomUUID().replaceAll('-', ''),
    filename: file.name,
    lines_total: lines.length,
    lines_parsed: parsed,
    lines_unparsed: lines.length - parsed,
  }
}
