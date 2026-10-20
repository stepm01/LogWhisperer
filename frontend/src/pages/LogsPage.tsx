import type { UploadResponse } from '../api'
import { navigate } from '../router'

/** Reads the upload result the upload page passed along, if this visit came from there. */
function uploadFromHistory(fileId: string): UploadResponse | null {
  const state: unknown = window.history.state
  if (state && typeof state === 'object' && 'upload' in state) {
    const upload = state.upload as UploadResponse
    if (upload.file_id === fileId) return upload
  }
  return null
}

/** Log table for one uploaded file. The table itself is #30; this shows the upload summary. */
function LogsPage({ fileId }: { fileId: string }) {
  const upload = uploadFromHistory(fileId)
  const number = (n: number) => n.toLocaleString()

  return (
    <>
      <p className="back">
        <a
          href="/"
          onClick={(event) => {
            event.preventDefault()
            navigate('/')
          }}
        >
          ← Upload another file
        </a>
      </p>

      <h1>{upload ? upload.filename : 'Logs'}</h1>

      {upload ? (
        <dl className="summary" aria-label="Upload summary">
          <div>
            <dt>Lines</dt>
            <dd>{number(upload.lines_total)}</dd>
          </div>
          <div>
            <dt>Parsed</dt>
            <dd>{number(upload.lines_parsed)}</dd>
          </div>
          <div>
            <dt>Not parsed</dt>
            <dd>{number(upload.lines_unparsed)}</dd>
          </div>
        </dl>
      ) : (
        <p className="lead">
          File <code>{fileId}</code>
        </p>
      )}

      <div className="placeholder">The log table for this file comes next (#30).</div>
    </>
  )
}

export default LogsPage
