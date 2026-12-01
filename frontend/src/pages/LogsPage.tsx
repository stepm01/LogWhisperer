import { useCallback, useEffect, useRef, useState } from 'react'
import { fetchFlaggedBlocks } from '../anomalies'
import { getLogs, type AnomalyBlock, type LogsResponse, type UploadResponse } from '../api'
import { DEFAULT_CHART_SETTINGS, readSavedChartSettings, saveChartSettings, writeChartSettings, type ChartSettings } from '../chartSettings'
import AnomalyPanel from '../components/AnomalyPanel'
import AskPanel from '../components/AskPanel'
import FilterBar from '../components/FilterBar'
import LogTable from '../components/LogTable'
import LogTimeline from '../components/LogTimeline'
import Pagination from '../components/Pagination'
import {
  hasFilters,
  NO_FILTERS,
  PAGE_SIZES,
  readParams,
  toLogsQuery,
  toSearchParams,
  type Filters,
  type LogParams,
} from '../logParams'
import { formatOf, levelsForFormat } from '../levels'
import { navigate, replaceSearch, useSearch } from '../router'

const MAX_BLOCK_IDS = 200

/** Reads the upload result the upload page passed along, if this visit came from there. */
function uploadFromHistory(fileId: string): UploadResponse | null {
  const state: unknown = window.history.state
  if (state && typeof state === 'object' && 'upload' in state) {
    const upload = state.upload as UploadResponse
    if (upload.file_id === fileId) return upload
  }
  return null
}

/** Updates part of the page's URL state, starting from what the URL says now. */
function updateParams(change: Partial<LogParams>) {
  replaceSearch(toSearchParams({ ...readParams(window.location.search), ...change }))
}

function replaceChartSettings(settings: ChartSettings) {
  const params = new URLSearchParams(window.location.search)
  writeChartSettings(params, settings)
  replaceSearch(params)
}

interface ResultCountProps {
  total: number
  page: number
  pageSize: number
  filtered: boolean
}

/** "Showing 51–100 of 1,234 matching lines", using `total` from the API. */
function ResultCount({ total, page, pageSize, filtered }: ResultCountProps) {
  const noun = `${filtered ? 'matching ' : ''}${total === 1 ? 'line' : 'lines'}`
  if (total === 0) return <>0 {noun}</>
  const first = (page - 1) * pageSize + 1
  const last = Math.min(page * pageSize, total)
  return (
    <>
      Showing {first.toLocaleString()}–{last.toLocaleString()} of <strong>{total.toLocaleString()}</strong> {noun}
    </>
  )
}

/** The latest finished request. `data` stays the last good page even if a later request failed. */
interface Result {
  key: string
  data: LogsResponse | null
  error: string | null
}

/** Browse one uploaded file's lines, a page at a time, with filters. */
function LogsPage({ fileId }: { fileId: string }) {
  const upload = uploadFromHistory(fileId)
  const search = useSearch()
  const params = readParams(search)
  const { page, pageSize, filters, block, flaggedOnly } = params
  const savedChart = readSavedChartSettings()
  const chartKind = params.chart?.kind ?? savedChart.kind ?? DEFAULT_CHART_SETTINGS.kind
  const chartInterval = params.chart?.interval ?? savedChart.interval ?? DEFAULT_CHART_SETTINGS.interval
  const needsChartParams = params.chart?.kind !== chartKind || params.chart?.interval !== chartInterval

  // Materialize defaults and inherited choices so a copied link carries the visible settings.
  useEffect(() => {
    if (needsChartParams && window.location.search === search) {
      replaceChartSettings({ kind: chartKind, interval: chartInterval })
    }
  }, [search, needsChartParams, chartKind, chartInterval])

  function changeChart(settings: ChartSettings) {
    saveChartSettings(settings)
    replaceChartSettings(settings)
  }
  const [result, setResult] = useState<Result | null>(null)
  const [flagged, setFlagged] = useState<Map<string, number> | undefined>(undefined)
  const [flaggedError, setFlaggedError] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const [focusedLine, setFocusedLine] = useState<number | null>(null)
  const toolbarRef = useRef<HTMLDivElement>(null)
  const activeFlagged = flaggedOnly ? flagged : undefined
  const activeFlaggedError = flaggedOnly && flaggedError

  const flaggedKey = flaggedOnly
    ? activeFlagged === undefined
      ? 'loading-flags'
      : activeFlaggedError
        ? 'flags-error'
        : `flags-${activeFlagged.size}`
    : 'flags-unused'
  const tableSearch = toSearchParams({ ...params, chart: undefined }).toString()
  const key = `${tableSearch}#${attempt}#${flaggedKey}`

  useEffect(() => {
    const controller = new AbortController()
    const current = readParams(tableSearch)
    const flaggedBlockIds = [...(activeFlagged?.keys() ?? [])]

    if (current.flaggedOnly) {
      if (activeFlagged === undefined) return () => controller.abort()
      if (activeFlaggedError || flaggedBlockIds.length > MAX_BLOCK_IDS || flaggedBlockIds.length === 0)
        return () => controller.abort()
    }

    getLogs(toLogsQuery(fileId, current, flaggedBlockIds), controller.signal)
      .then((data) => {
        const lastPage = Math.max(1, Math.ceil(data.total / current.pageSize))
        // A page past the end (old link, fewer matches): go to the last page instead.
        if (data.items.length === 0 && current.page > lastPage) updateParams({ page: lastPage })
        else setResult({ key, data, error: null })
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return
        const message = error instanceof Error ? error.message : 'Could not load lines.'
        setResult((previous) => ({ key, data: previous?.data ?? null, error: message }))
      })
    return () => controller.abort()
  }, [fileId, tableSearch, key, activeFlagged, activeFlaggedError])

  // Flagged blocks mark lines on every page; the panel reports any error itself.
  useEffect(() => {
    const controller = new AbortController()
    fetchFlaggedBlocks(fileId, controller.signal)
      .then((blocks) => {
        setFlagged(blocks)
        setFlaggedError(false)
      })
      .catch(() => {
        if (controller.signal.aborted) return
        setFlagged(new Map())
        setFlaggedError(true)
      })
    return () => controller.abort()
  }, [fileId, attempt])

  // HDFS or BGL: what the upload reported, or the unit IDs after a reload.
  // Flagged units first, then the IDs on the lines themselves, so a file whose
  // nodes were all scored normal still shows its own levels (#146).
  const unitIds = [...(flagged?.keys() ?? []), ...(result?.data?.items ?? []).flatMap((line) => line.block_ids)]
  const unitKind = formatOf(upload?.format, unitIds)
  const fileLevels = levelsForFormat(unitKind)
  const flaggedCount = flagged?.size ?? 0
  const flaggedFilterError = flaggedOnly
    ? flaggedError
      ? 'Could not load flagged blocks.'
      : flaggedCount > MAX_BLOCK_IDS
        ? `Only lines in flagged blocks is available for up to ${MAX_BLOCK_IDS} flagged blocks.`
        : null
    : null
  const noFlaggedMatches = flaggedOnly && flagged !== undefined && !flaggedError && flaggedCount === 0
  const localResult = noFlaggedMatches
    ? { total: 0, page, page_size: pageSize, items: [] }
    : null
  const loading = !localResult && !flaggedFilterError && result?.key !== key
  // Keep showing the last good page while the next one loads.
  const shown = flaggedFilterError ? null : (localResult ?? result?.data ?? null)
  const error = flaggedFilterError ?? (loading ? null : (result?.error ?? null))

  const pageCount = shown ? Math.max(1, Math.ceil(shown.total / pageSize)) : 1

  const changeFilters = useCallback((next: Filters) => {
    setFocusedLine(null)
    updateParams({ filters: next, page: 1 })
  }, [setFocusedLine])

  function changePage(next: number, scroll = false) {
    setFocusedLine(null)
    updateParams({ page: next })
    if (scroll) toolbarRef.current?.scrollIntoView({ block: 'start' })
  }

  /** Filters the table to the selected block while preserving the other filters. */
  function selectBlock(chosen: AnomalyBlock) {
    setFocusedLine(null)
    updateParams({
      page: 1,
      block: chosen.block_id,
      flaggedOnly: false,
    })
  }

  function changeFlaggedOnly(next: boolean) {
    setFocusedLine(null)
    updateParams({ page: 1, block: null, flaggedOnly: next })
  }

  function clearAllFilters() {
    setFocusedLine(null)
    updateParams({ page: 1, filters: NO_FILTERS, block: null, flaggedOnly: false })
  }

  function changePageSize(nextSize: number) {
    setFocusedLine(null)
    // Keep the first visible line on screen.
    const firstLine = (page - 1) * pageSize
    updateParams({ page: Math.floor(firstLine / nextSize) + 1, pageSize: nextSize })
  }

  /** Reveals a cited line in the unfiltered table, even when current filters hide it. */
  function revealEvidence(lineNo: number) {
    setFocusedLine(lineNo)
    updateParams({
      page: Math.ceil(lineNo / pageSize),
      filters: NO_FILTERS,
      block: null,
      flaggedOnly: false,
    })
  }

  const number = (n: number) => n.toLocaleString()
  const filtered = hasFilters(filters) || block !== null || flaggedOnly
  const canFilterFlagged = !flaggedError && flagged !== undefined && flaggedCount > 0 && flaggedCount <= MAX_BLOCK_IDS
  let flaggedNote: string | null = null
  if (flagged === undefined) flaggedNote = 'Loading flagged blocks…'
  else if (flaggedError) flaggedNote = 'Flagged blocks are unavailable.'
  else if (flaggedCount === 0) flaggedNote = 'No blocks are flagged.'
  else if (flaggedCount > MAX_BLOCK_IDS) flaggedNote = `Too many flagged blocks to filter at once (maximum ${MAX_BLOCK_IDS}).`

  const timelineBlocked = flaggedOnly && (flagged === undefined || Boolean(flaggedFilterError) || noFlaggedMatches)
  const timelineFilters = toLogsQuery(fileId, params, [...(activeFlagged?.keys() ?? [])])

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

      <AnomalyPanel
        fileId={fileId}
        selectedBlock={block}
        onSelect={selectBlock}
        onClearSelection={() => {
          setFocusedLine(null)
          updateParams({ page: 1, block: null })
        }}
        onRevealLine={revealEvidence}
      />

      <AskPanel fileId={fileId} onRevealLine={revealEvidence} />

      <FilterBar filters={filters} onChange={changeFilters} levels={fileLevels} />

      <div className="toolbar">
        <label className="check">
          <input
            type="checkbox"
            checked={flaggedOnly}
            disabled={!flaggedOnly && !canFilterFlagged}
            onChange={(event) => changeFlaggedOnly(event.target.checked)}
          />
          Only lines in flagged blocks
        </label>
        {flaggedNote && <span className="count">{flaggedNote}</span>}
      </div>

      <LogTimeline
        settings={{ kind: chartKind, interval: chartInterval }}
        onSettingsChange={changeChart}
        levels={fileLevels}
        unit={unitKind}
        range={{ start: filters.start, end: filters.end }}
        onSelectRange={(range) => changeFilters({ ...filters, ...range })}
        onClearRange={() => changeFilters({ ...filters, start: '', end: '' })}
        query={timelineBlocked ? null : {
          file_id: timelineFilters.file_id,
          q: timelineFilters.q,
          level: timelineFilters.level,
          start: timelineFilters.start,
          end: timelineFilters.end,
          block_id: timelineFilters.block_id,
        }}
        unavailable={flaggedFilterError ?? (noFlaggedMatches ? 'No timestamped lines match these filters.' : 'Loading flagged blocks…')}
      />

      {error && (
        <div className="alert alert-box" role="alert">
          <span>{error}</span>
          <button type="button" onClick={() => setAttempt((n) => n + 1)}>
            Try again
          </button>
        </div>
      )}

      {!shown && !error && <div className="placeholder">Loading lines…</div>}

      {shown && (
        <>
          <div ref={toolbarRef} className="toolbar">
            <p className="count" aria-live="polite">
              <ResultCount
                total={shown.total}
                page={Math.min(page, pageCount)}
                pageSize={pageSize}
                filtered={filtered}
              />
            </p>
            {shown.total > 0 && (
              <div className="toolbar-controls">
                <label className="page-size">
                  Rows per page
                  <select value={pageSize} onChange={(event) => changePageSize(Number(event.target.value))}>
                    {PAGE_SIZES.map((size) => (
                      <option key={size} value={size}>
                        {size}
                      </option>
                    ))}
                  </select>
                </label>
                <Pagination page={Math.min(page, pageCount)} pageCount={pageCount} onChange={changePage} />
              </div>
            )}
          </div>

          {shown.total > 0 ? (
            <div className={`table-wrap${loading ? ' table-loading' : ''}`} aria-busy={loading}>
              <LogTable items={shown.items} flagged={flagged} selectedBlock={block} focusedLine={focusedLine} />
            </div>
          ) : (
            <div className={`empty${loading ? ' table-loading' : ''}`} aria-busy={loading}>
              {filtered ? (
                <>
                  <p className="empty-title">No lines match these filters.</p>
                  <p>Try other words, more levels, or a wider time range.</p>
                  <button type="button" onClick={clearAllFilters}>
                    Clear filters
                  </button>
                </>
              ) : (
                <>
                  <p className="empty-title">No lines found for this file.</p>
                  <p>It may have been empty, or the link may be out of date.</p>
                  <button type="button" onClick={() => navigate('/')}>
                    Upload a file
                  </button>
                </>
              )}
            </div>
          )}

          {shown.items.length > 0 && (
            <div className="toolbar toolbar-bottom">
              <Pagination
                page={Math.min(page, pageCount)}
                pageCount={pageCount}
                onChange={(next) => changePage(next, true)}
              />
            </div>
          )}
        </>
      )}
    </>
  )
}

export default LogsPage
