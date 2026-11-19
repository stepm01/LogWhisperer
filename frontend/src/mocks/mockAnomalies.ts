/**
 * Stand-in for GET /api/anomalies until #63 is merged, answering with the exact
 * proposed contract. The blocks come from the #57 demo sample, so they match the
 * real lines the backend returns for that file; the scores are made up.
 * Delete this folder once the real endpoint exists.
 */

import type { AnomaliesQuery, AnomaliesResponse, AnomalyBlock } from '../api'
import { MOCK_BLOCKS } from './anomalyData'

const MODEL = 'sample-data'
const FLAG_THRESHOLD = 0.5
const DELAY_MS = 150

const BLOCKS: AnomalyBlock[] = MOCK_BLOCKS.map(([block_id, score, first_line, last_line, line_count]) => ({
  block_id,
  score,
  flagged: score >= FLAG_THRESHOLD,
  first_line,
  last_line,
  line_count,
}))

export function mockAnomalies(query: AnomaliesQuery, signal?: AbortSignal): Promise<AnomaliesResponse> {
  const page = query.page ?? 1
  const pageSize = query.page_size ?? 50
  const matching = query.flagged_only === false ? BLOCKS : BLOCKS.filter((block) => block.flagged)
  const response: AnomaliesResponse = {
    total: matching.length,
    page,
    page_size: pageSize,
    model: MODEL,
    items: matching.slice((page - 1) * pageSize, page * pageSize),
  }

  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => resolve(response), DELAY_MS)
    signal?.addEventListener(
      'abort',
      () => {
        clearTimeout(timer)
        reject(new DOMException('Request cancelled.', 'AbortError'))
      },
      { once: true },
    )
  })
}
