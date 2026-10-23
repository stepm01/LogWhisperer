import type { LogLine } from '../api'

/** `2008-11-09T20:35:18` -> `2008-11-09 20:35:18`. Shown as stored (UTC), never converted. */
function formatTimestamp(timestamp: string | null): string {
  return timestamp ? timestamp.replace('T', ' ').slice(0, 19) : ''
}

function levelClass(level: string | null): string {
  if (level === 'ERROR' || level === 'FATAL') return 'level level-error'
  if (level === 'WARN') return 'level level-warn'
  return 'level'
}

/** One page of log lines. Lines that didn't parse span the row as raw text. */
function LogTable({ items }: { items: LogLine[] }) {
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
        {items.map((line) =>
          line.parsed ? (
            <tr key={line.line_no}>
              <td className="col-line">{line.line_no}</td>
              <td className="col-time">{formatTimestamp(line.timestamp)}</td>
              <td className={levelClass(line.level)}>{line.level}</td>
              <td className="col-component">{line.component}</td>
              <td className="col-message">{line.message}</td>
            </tr>
          ) : (
            <tr key={line.line_no} className="row-raw">
              <td className="col-line">{line.line_no}</td>
              <td colSpan={4} className="col-message">
                <span className="tag" title="This line didn't match the HDFS format, so it's shown as is.">
                  Not parsed
                </span>
                {line.raw.trimEnd()}
              </td>
            </tr>
          ),
        )}
      </tbody>
    </table>
  )
}

export default LogTable
