/** Flagged blocks for marking lines in the log table. */

import { getAnomalies } from './api'

const PAGE_SIZE = 200
/** Stop after this many pages (2,000 blocks); more flags than that wouldn't help anyone. */
const MAX_PAGES = 10

/** Block ID -> score for every flagged block in the file, read a page at a time. */
export async function fetchFlaggedBlocks(fileId: string, signal?: AbortSignal): Promise<Map<string, number>> {
  const flagged = new Map<string, number>()
  for (let page = 1; page <= MAX_PAGES; page++) {
    const response = await getAnomalies(
      { file_id: fileId, flagged_only: true, page, page_size: PAGE_SIZE },
      signal,
    )
    for (const block of response.items) flagged.set(block.block_id, block.score)
    if (response.items.length < PAGE_SIZE || flagged.size >= response.total) break
  }
  return flagged
}

/** The highest score among a line's flagged blocks, or null if none is flagged. */
export function flaggedScore(blockIds: string[], flagged: Map<string, number>): number | null {
  let best: number | null = null
  for (const id of blockIds) {
    const score = flagged.get(id)
    if (score !== undefined && (best === null || score > best)) best = score
  }
  return best
}

export function formatScore(score: number): string {
  return score.toFixed(2)
}
