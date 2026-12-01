/**
 * The log page's state as it lives in the URL:
 * `?page=3&size=100&q=exception&level=WARN&level=ERROR&start=2008-11-09T20:30&end=2008-11-09T21:00`,
 * plus `block=blk_...` or `block=bgl_node_...` for one scored unit, or
 * `flagged=1` for every flagged one.
 */

import type { LogsQuery } from './api'
import { readChartSettings, writeChartSettings, type ChartSettings } from './chartSettings'
import { ALL_LEVELS, BGL_NODE_ID, HDFS_BLOCK_ID } from './levels'

/** The levels offered when the file's own levels aren't known yet (#146). */
export const LEVELS = ['INFO', 'WARN', 'ERROR']
export const PAGE_SIZES = [50, 100, 200]
export const DEFAULT_PAGE_SIZE = 50

export interface Filters {
  q: string
  levels: string[]
  /** `<input type="datetime-local">` values, e.g. `2008-11-09T20:30`, or ''. */
  start: string
  end: string
}

export const NO_FILTERS: Filters = { q: '', levels: [], start: '', end: '' }

export interface LogParams {
  page: number
  pageSize: number
  filters: Filters
  /** The block selected from the anomaly panel, or null. */
  block: string | null
  /** Whether the table should include only lines from flagged blocks. */
  flaggedOnly: boolean
  chart?: Partial<ChartSettings>
}

const LOCAL_DATE_TIME = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/
/** A scored unit: an HDFS block or a BGL node (AGENTS.md). */
const UNIT_ID = (value: string): boolean => HDFS_BLOCK_ID.test(value) || BGL_NODE_ID.test(value)

export function readParams(search: string): LogParams {
  const params = new URLSearchParams(search)
  const page = Number(params.get('page'))
  const size = Number(params.get('size'))
  const blockValue = params.get('block') ?? ''
  const block = UNIT_ID(blockValue) ? blockValue : null
  const time = (key: string) => {
    const value = params.get(key) ?? ''
    return LOCAL_DATE_TIME.test(value) ? value : ''
  }
  return {
    page: Number.isInteger(page) && page >= 1 ? page : 1,
    pageSize: PAGE_SIZES.includes(size) ? size : DEFAULT_PAGE_SIZE,
    filters: {
      q: params.get('q') ?? '',
      levels: ALL_LEVELS.filter((level) => params.getAll('level').includes(level)),
      start: time('start'),
      end: time('end'),
    },
    block,
    flaggedOnly: block === null && params.get('flagged') === '1',
    chart: readChartSettings(params),
  }
}

export function toSearchParams({ page, pageSize, filters, block, flaggedOnly, chart }: LogParams): URLSearchParams {
  const params = new URLSearchParams()
  if (page !== 1) params.set('page', String(page))
  if (pageSize !== DEFAULT_PAGE_SIZE) params.set('size', String(pageSize))
  if (filters.q.trim()) params.set('q', filters.q.trim())
  for (const level of filters.levels) params.append('level', level)
  if (filters.start) params.set('start', filters.start)
  if (filters.end) params.set('end', filters.end)
  if (block) params.set('block', block)
  else if (flaggedOnly) params.set('flagged', '1')
  if (chart) writeChartSettings(params, chart)
  return params
}

export function hasFilters(filters: Filters): boolean {
  return Boolean(filters.q.trim() || filters.levels.length || filters.start || filters.end)
}

export function sameFilters(a: Filters, b: Filters): boolean {
  return a.q === b.q && a.start === b.start && a.end === b.end && a.levels.join() === b.levels.join()
}

/** Returns a message if the time range can't match anything, else null. */
export function rangeProblem(filters: Filters): string | null {
  return filters.start && filters.end && filters.start > filters.end ? 'The start time is after the end time.' : null
}

/**
 * Builds the API query. The time pickers work in whole minutes, so `start`
 * covers its minute from :00 and `end` covers its minute up to :59.
 */
export function toLogsQuery(
  fileId: string,
  { page, pageSize, filters, block, flaggedOnly }: LogParams,
  flaggedBlockIds: string[] = [],
): LogsQuery {
  const blockIds = block ? [block] : flaggedOnly ? flaggedBlockIds : undefined
  return {
    file_id: fileId,
    page,
    page_size: pageSize,
    q: filters.q.trim() || undefined,
    level: filters.levels.length ? filters.levels : undefined,
    start: filters.start ? `${filters.start}:00` : undefined,
    end: filters.end ? `${filters.end}:59` : undefined,
    block_id: blockIds?.length ? blockIds : undefined,
  }
}
