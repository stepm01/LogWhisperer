import { unitKindOf, unitNoun } from '../levels'
import { useEffect, useId, useState } from 'react'
import { ApiError, getAnomalies, MOCK_ANOMALIES, type AnomaliesResponse, type AnomalyBlock } from '../api'
import { formatScore } from '../anomalies'
import BlockExplanation from './BlockExplanation'
import Pagination from './Pagination'

const PAGE_SIZE = 10

interface AnomalyPanelProps {
  fileId: string
  selectedBlock: string | null
  onSelect: (block: AnomalyBlock) => void
  onClearSelection: () => void
  onRevealLine: (lineNo: number) => void
}

interface Result {
  key: string
  data: AnomaliesResponse | null
  error: string | null
}

const UNAVAILABLE = "Anomaly scores aren't available yet."

function errorMessage(error: unknown): string {
  // Until #63 is merged the endpoint doesn't exist; that's expected, not a failure.
  if (error instanceof ApiError && error.status === 404) return UNAVAILABLE
  return error instanceof Error ? error.message : 'Could not load anomaly scores.'
}

/**
 * The file's blocks ranked by anomaly score, most unusual first. Clicking a block
 * filters the log table to its lines. "Show only flagged" hides blocks below the
 * model's threshold.
 */
function AnomalyPanel({ fileId, selectedBlock, onSelect, onClearSelection, onRevealLine }: AnomalyPanelProps) {
  const headingId = useId()
  const [flaggedOnly, setFlaggedOnly] = useState(true)
  const [page, setPage] = useState(1)
  const [result, setResult] = useState<Result | null>(null)

  const key = `${fileId}#${flaggedOnly}#${page}`

  useEffect(() => {
    const controller = new AbortController()
    getAnomalies({ file_id: fileId, flagged_only: flaggedOnly, page, page_size: PAGE_SIZE }, controller.signal)
      .then((data) => setResult({ key, data, error: null }))
      .catch((error: unknown) => {
        if (controller.signal.aborted) return
        setResult((previous) => ({ key, data: previous?.data ?? null, error: errorMessage(error) }))
      })
    return () => controller.abort()
  }, [fileId, flaggedOnly, page, key])

  const loading = result?.key !== key
  const data = result?.key.startsWith(`${fileId}#`) ? result.data : null
  const error = loading ? null : (result?.error ?? null)
  const pageCount = data ? Math.max(1, Math.ceil(data.total / PAGE_SIZE)) : 1
  // What this file's scored units are: HDFS blocks or BGL nodes (#146).
  const kind = unitKindOf((data?.items ?? []).map((item) => item.block_id))
  const noun = unitNoun(kind)
  const Noun = noun === 'node' ? 'Node' : 'Block'
  const formatName = kind === 'bgl' ? 'BGL' : 'HDFS'

  return (
    <section className="anomalies" aria-labelledby={headingId}>
      <div className="anomalies-head">
        <h2 id={headingId}>Unusual {noun}s</h2>
        {data && (
          <span className="count">
            {data.total.toLocaleString()} {flaggedOnly ? 'flagged' : 'scored'}
          </span>
        )}
        {MOCK_ANOMALIES && (
          <span className="tag" title="GET /api/anomalies isn't merged yet (#63); these scores are made up.">
            Sample anomaly data
          </span>
        )}
        <label className="check anomalies-toggle">
          <input
            type="checkbox"
            checked={flaggedOnly}
            onChange={(event) => {
              setFlaggedOnly(event.target.checked)
              setPage(1)
            }}
          />
          Show only flagged
        </label>
      </div>

      <p className="anomalies-help">
        Each {formatName} {noun} is scored{data?.model ? <> by <code>{data.model}</code></> : null}; higher scores are
        more unusual. Choose a {noun} to show only its lines.
        {selectedBlock && (
          <>
            {' '}
            <button type="button" className="link-button" onClick={onClearSelection}>
              Clear {noun} filter
            </button>
          </>
        )}
      </p>

      {error === UNAVAILABLE && <p className="anomalies-empty">{error}</p>}
      {error && error !== UNAVAILABLE && (
        <p className="alert" role="alert">
          {error}
        </p>
      )}

      {!data && !error && <p className="placeholder">Loading anomaly scores…</p>}

      {data && data.total === 0 && !error && (
        <p className="anomalies-empty">
          {flaggedOnly ? `No ${noun}s were flagged in this file.` : `No ${noun}s were scored.`}
        </p>
      )}

      {data && data.items.length > 0 && (
        <div className={`table-wrap${loading ? ' table-loading' : ''}`} aria-busy={loading}>
          <table className="anomaly-table">
            <thead>
              <tr>
                <th scope="col">{Noun}</th>
                <th scope="col" className="col-num">
                  Score
                </th>
                <th scope="col" className="col-num">
                  Lines
                </th>
                <th scope="col" className="col-num">
                  Line range
                </th>
                <th scope="col">Explanation</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((block) => {
                const selected = block.block_id === selectedBlock
                return (
                  <tr key={block.block_id} className={selected ? 'row-selected' : undefined}>
                    <td>
                      <button
                        type="button"
                        className="link-button block-link"
                        aria-current={selected ? 'true' : undefined}
                        onClick={() => onSelect(block)}
                      >
                        {block.block_id}
                      </button>
                      {!block.flagged && <span className="tag">Not flagged</span>}
                    </td>
                    <td className="col-num">
                      <strong>{formatScore(block.score)}</strong>
                    </td>
                    <td className="col-num">{block.line_count.toLocaleString()}</td>
                    <td className="col-num">
                      {block.first_line.toLocaleString()}–{block.last_line.toLocaleString()}
                    </td>
                    <td>
                      <BlockExplanation
                        key={fileId}
                        fileId={fileId}
                        blockId={block.block_id}
                        onRevealLine={onRevealLine}
                      />
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}

      {data && pageCount > 1 && (
        <div className="toolbar toolbar-bottom">
          <Pagination page={Math.min(page, pageCount)} pageCount={pageCount} onChange={setPage} />
        </div>
      )}
    </section>
  )
}

export default AnomalyPanel
