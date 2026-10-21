import { useEffect, useRef, useState, type ChangeEvent, type DragEvent } from 'react'
import { uploadLog } from '../api'
import { ACCEPTED_EXTENSIONS, checkLogFile, formatBytes } from '../files'
import { logsPath, navigate } from '../router'

type Upload =
  | { state: 'idle' }
  | { state: 'sending'; fraction: number }
  | { state: 'processing' }
  | { state: 'error'; message: string }

function UploadPage() {
  const [file, setFile] = useState<File | null>(null)
  const [upload, setUpload] = useState<Upload>({ state: 'idle' })
  const [dragging, setDragging] = useState(false)
  const inputRef = useRef<HTMLInputElement>(null)
  const controllerRef = useRef<AbortController | null>(null)

  const busy = upload.state === 'sending' || upload.state === 'processing'

  // Cancel an in-flight upload if the user leaves the page.
  useEffect(() => () => controllerRef.current?.abort(), [])

  function choose(next: File | undefined) {
    if (!next || busy) return
    setFile(next)
    const problem = checkLogFile(next)
    setUpload(problem ? { state: 'error', message: problem.message } : { state: 'idle' })
  }

  function onInputChange(event: ChangeEvent<HTMLInputElement>) {
    choose(event.target.files?.[0])
    event.target.value = '' // lets the same file be picked again
  }

  function onDrop(event: DragEvent<HTMLLabelElement>) {
    event.preventDefault()
    setDragging(false)
    choose(event.dataTransfer.files[0])
  }

  function clear() {
    setFile(null)
    setUpload({ state: 'idle' })
    inputRef.current?.focus()
  }

  async function start() {
    if (!file) return
    const controller = new AbortController()
    controllerRef.current = controller
    setUpload({ state: 'sending', fraction: 0 })
    try {
      const result = await uploadLog(file, {
        signal: controller.signal,
        onProgress: (fraction) =>
          setUpload(fraction < 1 ? { state: 'sending', fraction } : { state: 'processing' }),
      })
      navigate(logsPath(result.file_id), { upload: result })
    } catch (error) {
      if (controller.signal.aborted) {
        setUpload({ state: 'idle' })
        return
      }
      const message = error instanceof Error ? error.message : 'Upload failed.'
      setUpload({ state: 'error', message })
    } finally {
      controllerRef.current = null
    }
  }

  const fileProblem = file ? checkLogFile(file) : null

  return (
    <>
      <h1>Upload a log file</h1>
      <p className="lead">Upload a system log to browse and search it.</p>

      <label
        className={`dropzone${dragging ? ' dropzone-active' : ''}${busy ? ' dropzone-disabled' : ''}`}
        onDragOver={(event) => {
          event.preventDefault()
          if (!busy) setDragging(true)
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
      >
        <input
          ref={inputRef}
          className="visually-hidden"
          type="file"
          accept={ACCEPTED_EXTENSIONS.join(',')}
          onChange={onInputChange}
          disabled={busy}
        />
        <span className="dropzone-title">
          Drag a file here, or <span className="link">choose a file</span>
        </span>
        <span className="dropzone-hint">.log or .txt, up to 200 MB</span>
      </label>

      {file && (
        <div className="file-card">
          <div className="file-row">
            <div className="file-info">
              <span className="file-name">{file.name}</span>
              <span className="file-size">{formatBytes(file.size)}</span>
            </div>
            <div className="file-actions">
              {busy ? (
                <button type="button" onClick={() => controllerRef.current?.abort()}>
                  Cancel
                </button>
              ) : (
                <>
                  <button type="button" onClick={clear}>
                    Remove
                  </button>
                  <button
                    type="button"
                    className="button-primary"
                    onClick={start}
                    disabled={fileProblem !== null}
                  >
                    {upload.state === 'error' && !fileProblem ? 'Try again' : 'Upload'}
                  </button>
                </>
              )}
            </div>
          </div>

          {upload.state === 'sending' && (
            <div className="progress">
              <label htmlFor="upload-progress">Uploading… {Math.round(upload.fraction * 100)}%</label>
              <progress id="upload-progress" max={1} value={upload.fraction} />
            </div>
          )}

          {upload.state === 'processing' && (
            <div className="progress">
              <label htmlFor="upload-progress">Reading lines… this can take a moment for big files.</label>
              <progress id="upload-progress" />
            </div>
          )}

          {upload.state === 'error' && (
            <p className="alert" role="alert">
              {upload.message}
            </p>
          )}
        </div>
      )}
    </>
  )
}

export default UploadPage
