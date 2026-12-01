import { ApiError, type AskModel, type AskResponse, type LogLine } from '../api'

const DEMO_LINE: Omit<LogLine, 'file_id'> = {
  line_no: 1,
  timestamp: '2008-11-09T20:35:33',
  pid: 148,
  level: 'INFO',
  component: 'dfs.DataNode$DataXceiver',
  message:
    'Receiving block blk_8595954612153362607 src: /10.251.126.255:57360 dest: /10.251.126.255:50010',
  raw: '081109 203533 148 INFO dfs.DataNode$DataXceiver: Receiving block blk_8595954612153362607 src: /10.251.126.255:57360 dest: /10.251.126.255:50010',
  parsed: true,
  block_ids: ['blk_8595954612153362607'],
}

/** A short delay makes the development loading state visible and remains abortable. */
function waitForMock(signal?: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(new DOMException('Question cancelled.', 'AbortError'))
      return
    }

    const timeout = window.setTimeout(resolve, 300)
    signal?.addEventListener(
      'abort',
      () => {
        window.clearTimeout(timeout)
        reject(new DOMException('Question cancelled.', 'AbortError'))
      },
      { once: true },
    )
  })
}

/**
 * Development-only POST /api/ask fixture. Special words exercise every UI state:
 * "cpu" is unsupported, "unknown" has no match, and "errors" is an exact zero.
 */
export async function mockAsk(
  fileId: string, question: string, signal?: AbortSignal, selection: AskModel = 'api',
): Promise<AskResponse> {
  await waitForMock(signal)
  const normalized = question.toLowerCase()
  const model = selection === 'ours' ? 'mock-fine-tuned-query' : 'mock-ask-v1'
  if (selection === 'ours' && normalized.includes('unavailable')) {
    throw new ApiError(502, 'The language model is unavailable.')
  }

  if (normalized.includes('cpu')) {
    return {
      status: 'unsupported',
      answer: 'CPU usage is not present in the uploaded log.',
      query: null,
      lines: [],
      model,
      took_ms: 300,
    }
  }

  if (normalized.includes('unknown')) {
    return {
      status: 'no_match',
      answer: "I don't know.",
      query: { size: 20, query: { bool: { filter: [{ term: { file_id: fileId } }] } } },
      lines: [],
      model,
      took_ms: 300,
    }
  }

  if (normalized.includes('error')) {
    return {
      status: 'answered',
      answer: 'There are 0 matching log lines.',
      query: {
        size: 0,
        track_total_hits: true,
        query: { bool: { filter: [{ term: { file_id: fileId } }, { term: { level: 'ERROR' } }] } },
      },
      lines: [],
      model,
      took_ms: 300,
    }
  }

  return {
    status: 'answered',
    answer: 'The file begins with a DataNode receiving a block on line 1.',
    query: {
      size: 20,
      query: { bool: { filter: [{ term: { file_id: fileId } }] } },
      sort: [{ line_no: 'asc' }],
    },
    lines: [{ ...DEMO_LINE, file_id: fileId }],
    model,
    took_ms: 300,
  }
}
