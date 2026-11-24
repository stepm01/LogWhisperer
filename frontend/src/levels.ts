/**
 * What a log file's own levels and scored units are called (#146).
 *
 * HDFS files use INFO/WARN/ERROR and `blk_...` blocks; BGL files use
 * INFO/WARNING/SEVERE/ERROR/FATAL/FAILURE and `bgl_node_...` nodes (both
 * formats are specified in AGENTS.md). The screens take the format from the
 * upload response, or from the scored unit IDs after a reload, so nothing on
 * them is hard-coded to one format.
 */

/** Every level either format can produce, least to most severe. */
export const ALL_LEVELS = [
  'INFO',
  'WARNING',
  'WARN',
  'SEVERE',
  'ERROR',
  'FATAL',
  'FAILURE',
] as const

export type Severity = 'info' | 'warn' | 'error'

const SEVERITY: Record<string, Severity> = {
  WARN: 'warn',
  WARNING: 'warn',
  SEVERE: 'error',
  ERROR: 'error',
  FATAL: 'error',
  FAILURE: 'error',
}

/** How a level should read: anything unrecognised is ordinary. */
export function severityOf(level: string | null | undefined): Severity {
  return (level && SEVERITY[level]) || 'info'
}

/**
 * The levels that appear in a histogram, in severity order. This is what the
 * file really contains, so the timeline charts the levels it has rather than
 * every level its format allows. Any level outside ALL_LEVELS follows,
 * alphabetically.
 */
export function levelsInFile(histogram: { buckets: { levels: Record<string, number> }[] } | null): string[] {
  const present = new Set<string>()
  for (const bucket of histogram?.buckets ?? []) {
    for (const [level, count] of Object.entries(bucket.levels)) {
      if (count > 0) present.add(level)
    }
  }
  const known: string[] = ALL_LEVELS.filter((level) => present.has(level))
  const rest = [...present].filter((level) => !known.includes(level)).sort()
  return [...known, ...rest]
}

/** The levels each format can produce, from AGENTS.md's two format sections. */
const FORMAT_LEVELS: Record<UnitKind, string[]> = {
  hdfs: ['INFO', 'WARN', 'ERROR'],
  bgl: ['INFO', 'WARNING', 'SEVERE', 'ERROR', 'FATAL', 'FAILURE'],
  unknown: ['INFO', 'WARN', 'ERROR'],
}

/**
 * The levels to offer for a file of this format, in severity order. An unknown
 * format keeps the HDFS levels, so the screens look as they do today.
 */
export function levelsForFormat(format: UnitKind): string[] {
  return FORMAT_LEVELS[format] ?? FORMAT_LEVELS.unknown
}

/**
 * The file's format: what the upload reported, or, after a reload when that is
 * gone, what the scored unit IDs say.
 */
export function formatOf(reported: string | undefined, unitIds: readonly string[]): UnitKind {
  if (reported === 'hdfs' || reported === 'bgl') return reported
  return unitKindOf(unitIds)
}

export interface Series {
  key: string
  label: string
  className: string
  dash: string | undefined
}

const TOTAL: Series = { key: 'total', label: 'Total', className: 'timeline-total', dash: undefined }

/**
 * The timeline's series: the total, then the most severe warning level and the
 * most severe error level the file has. An HDFS file keeps Total, WARN, ERROR.
 */
export function chartSeries(levels: string[]): Series[] {
  const ordered = ALL_LEVELS.filter((level) => levels.includes(level))
  const pick = (severity: Severity): Series | null => {
    const match = [...ordered].reverse().find((level) => severityOf(level) === severity)
    return match
      ? { key: match, label: match, className: `timeline-${severity}`, dash: severity === 'warn' ? '8 4' : '2 4' }
      : null
  }
  return [TOTAL, pick('warn'), pick('error')].filter((series): series is Series => series !== null)
}

export type UnitKind = 'hdfs' | 'bgl' | 'unknown'

export const HDFS_BLOCK_ID = /^blk_-?\d+$/
export const BGL_NODE_ID = /^bgl_node_[A-Z0-9][A-Z0-9:_-]{0,63}$/

/** Which format scored these units: every ID has to agree, or it's unknown. */
export function unitKindOf(ids: readonly string[]): UnitKind {
  if (ids.length === 0) return 'unknown'
  if (ids.every((id) => HDFS_BLOCK_ID.test(id))) return 'hdfs'
  if (ids.every((id) => BGL_NODE_ID.test(id))) return 'bgl'
  return 'unknown'
}

/** What one scored unit is called on screen. */
export function unitNoun(kind: UnitKind): 'block' | 'node' {
  return kind === 'bgl' ? 'node' : 'block'
}
