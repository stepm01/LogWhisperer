import { severityOf } from '../levels'
import { useEffect, useRef, type Ref } from 'react'
import type { LogLine } from '../api'
import { flaggedScore, formatScore } from '../anomalies'

/** `2008-11-09T20:35:18` -> `2008-11-09 20:35:18`. Shown as stored (UTC), never converted. */
function formatTimestamp(timestamp: string | null): string {
  return timestamp ? timestamp.replace('T', ' ').slice(0, 19) : ''
}

function levelClass(level: string | null): string {
  const severity = severityOf(level)
  return severity === 'info' ? 'level' : `level level-${severity}`
}

const NO_FLAGS = new Map<string, number>()

interface LogTableProps {
  items: LogLine[]
  /** Block ID -> score for flagged blocks; lines in them are marked. */
  flagged?: Map<string, number>
  /** A block chosen in the anomaly panel; its lines are outlined and scrolled to. */
  selectedBlock?: string | null
  /** An evidence line chosen in the ask panel; it is marked, scrolled to and focused. */
  focusedLine?: number | null
}

/** Marks a line in a flagged block with an icon and a label, not color alone. */
function FlagTag({ score }: { score: number }) {
  return (
    <span
      className="tag tag-flagged"
      title={`This line belongs to a block flagged as unusual (score ${formatScore(score)}; higher is more unusual).`}
    >
      <span aria-hidden="true">⚠ </span>
      Unusual {formatScore(score)}
    </span>
  )
}

/**
 * One page of log lines. Lines that didn't parse span the row as raw text.
 * Lines in flagged blocks are marked, and the selected block's lines outlined.
 */
function LogTable({ items, flagged = NO_FLAGS, selectedBlock = null, focusedLine = null }: LogTableProps) {
  const firstSelected = useRef<HTMLTableRowElement>(null)
  const focusedRow = useRef<HTMLTableRowElement>(null)
  const firstSelectedLine = selectedBlock
    ? items.find((line) => line.block_ids.includes(selectedBlock))?.line_no
    : undefined

  // Bring the chosen block's first line on this page into view.
  useEffect(() => {
    firstSelected.current?.scrollIntoView({ block: 'center' })
  }, [selectedBlock, firstSelectedLine])

  // Evidence navigation loads the right unfiltered page first, then focuses its row.
  useEffect(() => {
    const row = focusedRow.current
    if (!row) return
    row.scrollIntoView({ block: 'center' })
    row.focus({ preventScroll: true })
  }, [focusedLine, items])

  return (
    <table className="log-table">
      <thead>
        <tr>
          <th scope="col" className="col-line">
            Line
          </th>
          <th scope="col" className="col-time">
            Timestamp (UTC)
          </th>
          <th scope="col" className="col-level">
            Level
          </th>
          <th scope="col" className="col-component">
            Component
          </th>
          <th scope="col">Message</th>
        </tr>
      </thead>
      <tbody>
        {items.map((line) => {
          const focused = line.line_no === focusedLine
          const rowRef = focused ? focusedRow : undefined
          if (!line.parsed)
            return <RawRow key={line.line_no} line={line} focused={focused} rowRef={rowRef} />
          const score = flaggedScore(line.block_ids, flagged)
          const selected = selectedBlock !== null && line.block_ids.includes(selectedBlock)
          const classes = [score !== null && 'row-flagged', selected && 'row-selected', focused && 'row-focused']
            .filter(Boolean)
            .join(' ')
          return (
            <tr
              key={line.line_no}
              ref={focused ? focusedRow : line.line_no === firstSelectedLine ? firstSelected : undefined}
              className={classes || undefined}
              tabIndex={focused ? -1 : undefined}
            >
              <td className="col-line">{line.line_no}</td>
              <td className="col-time">{formatTimestamp(line.timestamp)}</td>
              <td className={levelClass(line.level)}>{line.level}</td>
              <td className="col-component">{line.component}</td>
              <td className="col-message">
                {score !== null && <FlagTag score={score} />}
                {line.message}
              </td>
            </tr>
          )
        })}
      </tbody>
    </table>
  )
}

/** A line that didn't parse spans the row as raw text. */
function RawRow({ line, focused, rowRef }: { line: LogLine; focused: boolean; rowRef?: Ref<HTMLTableRowElement> }) {
  return (
    <tr ref={rowRef} className={`row-raw${focused ? ' row-focused' : ''}`} tabIndex={focused ? -1 : undefined}>
      <td className="col-line">{line.line_no}</td>
      <td colSpan={4} className="col-message">
        <span className="tag" title="This line didn't match the HDFS format, so it's shown as is.">
          Not parsed
        </span>
        {line.raw.trimEnd()}
      </td>
    </tr>
  )
}

export default LogTable
