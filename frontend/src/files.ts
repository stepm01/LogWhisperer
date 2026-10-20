/** Upload limits and messages from the AGENTS.md contract for POST /api/logs/upload. */

export const MAX_UPLOAD_BYTES = 200 * 1024 * 1024
export const ACCEPTED_EXTENSIONS = ['.log', '.txt']

export interface FileProblem {
  status: number
  message: string
}

/**
 * Checks a file against the same rules the backend applies, with the same
 * messages, so users find out before a long upload. The backend still decides.
 */
export function checkLogFile(file: File): FileProblem | null {
  const name = file.name.toLowerCase()
  if (!ACCEPTED_EXTENSIONS.some((ext) => name.endsWith(ext))) {
    return { status: 400, message: 'Only .log and .txt files are supported.' }
  }
  if (file.size === 0) return { status: 400, message: 'File is empty.' }
  if (file.size > MAX_UPLOAD_BYTES) return { status: 413, message: 'File is larger than 200 MB.' }
  return null
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}
