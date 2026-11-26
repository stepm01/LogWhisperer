import { act, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import type { AskResponse } from '../api'
import AskPanel from './AskPanel'

const question = 'What happened first?'
const result: AskResponse = {
  status: 'answered',
  answer: 'The file starts with a warning.',
  model: 'backend-model-id',
  took_ms: 100,
  query: { size: 20 },
  lines: [{
    file_id: 'first',
    line_no: 3,
    timestamp: null,
    level: 'WARN',
    component: null,
    pid: null,
    parsed: true,
    message: 'Warning message',
    raw: 'Warning message',
    block_ids: [],
  }],
}

const fetchAsk = vi.fn<typeof fetch>()

beforeEach(() => {
  vi.stubEnv('VITE_ASK_MODEL_SELECTION', 'true')
  vi.stubEnv('VITE_MOCK_ASK', 'false')
  vi.stubGlobal('fetch', fetchAsk)
  fetchAsk.mockReset()
  sessionStorage.clear()
})

afterEach(() => {
  vi.unstubAllEnvs()
  vi.unstubAllGlobals()
  sessionStorage.clear()
})

function submit() {
  fireEvent.change(screen.getByLabelText('Question'), { target: { value: question } })
  fireEvent.click(screen.getByRole('button', { name: 'Ask' }))
}

function chooseOurs() {
  fireEvent.change(screen.getByLabelText('Query model'), { target: { value: 'ours' } })
}

function expectRequest(fileId: string, model?: 'api' | 'ours') {
  const [url, init] = fetchAsk.mock.lastCall!
  expect(url).toEqual(expect.stringMatching(/\/api\/ask$/))
  expect(init?.method).toBe('POST')
  expect(JSON.parse(String(init?.body))).toEqual({ file_id: fileId, question, ...(model && { model }) })
}

it('US-10-T-4 AC1/AC2 sends both choices, displays reported identities and retains the choice across files', async () => {
  const reveal = vi.fn()
  fetchAsk.mockResolvedValueOnce(Response.json(result))
    .mockResolvedValueOnce(Response.json({ ...result, model: 'reported-local-id' }))
    .mockResolvedValueOnce(Response.json({ ...result, model: 'reported-local-id' }))
  const { rerender } = render(<AskPanel key="first" fileId="first" onRevealLine={reveal} />)

  expect(screen.getByLabelText('Query model')).toHaveValue('api')
  submit()
  expectRequest('first', 'api')
  expect(await screen.findByText('Model: backend-model-id')).toBeVisible()
  expect(screen.getByText(result.answer)).toBeVisible()
  fireEvent.click(screen.getByRole('button', { name: 'Line 3' }))
  expect(reveal).toHaveBeenCalledWith(3)
  fireEvent.click(screen.getByText('Show query'))
  expect(screen.getByText(/"size": 20/)).toBeVisible()

  chooseOurs()
  submit()
  expectRequest('first', 'ours')
  expect(await screen.findByText('Model: reported-local-id')).toBeVisible()

  rerender(<AskPanel key="second" fileId="second" onRevealLine={reveal} />)
  expect(screen.getByLabelText('Query model')).toHaveValue('ours')
  submit()
  expectRequest('second', 'ours')
  expect(await screen.findByText('Model: reported-local-id')).toBeVisible()
})

it.each([
  ['no_match', "I don't know."],
  ['unsupported', 'CPU usage is unavailable.'],
])('US-10-T-4 AC2 displays a %s response', async (status, answer) => {
  fetchAsk.mockResolvedValueOnce(Response.json({ ...result, status, answer, lines: [], query: null }))
  render(<AskPanel fileId="first" onRevealLine={vi.fn()} />)
  chooseOurs()
  submit()

  expect(await screen.findByText(answer)).toBeVisible()
  expect(screen.getByText('Model: backend-model-id')).toBeVisible()
})

it('US-10-T-4 AC3 offers an explicit API switch for an ours 502 and keeps the question', async () => {
  const unavailable = () => Response.json({ detail: 'The language model is unavailable.' }, { status: 502 })
  fetchAsk.mockResolvedValueOnce(unavailable()).mockResolvedValueOnce(unavailable())
  render(<AskPanel fileId="first" onRevealLine={vi.fn()} />)
  chooseOurs()
  submit()

  expect(await screen.findByRole('alert')).toHaveTextContent('Could not complete the request with our model.')
  fireEvent.click(screen.getByRole('button', { name: 'Switch to API model' }))
  expect(screen.getByLabelText('Query model')).toHaveValue('api')
  expect(screen.getByLabelText('Question')).toHaveValue(question)
  expect(fetchAsk).toHaveBeenCalledTimes(1)

  fireEvent.click(screen.getByRole('button', { name: 'Ask' }))
  expectRequest('first', 'api')
  expect(await screen.findByRole('alert')).toHaveTextContent('The language model is unavailable.')
  expect(screen.queryByRole('button', { name: 'Switch to API model' })).toBeNull()
})

it('US-10-T-4 AC4 aborts a pending request and ignores a late response after switching', async () => {
  let resolveFirst!: (response: Response) => void
  fetchAsk.mockReturnValueOnce(new Promise((resolve) => { resolveFirst = resolve }))
    .mockResolvedValueOnce(Response.json({ ...result, model: 'reported-local-id' }))
  render(<AskPanel fileId="first" onRevealLine={vi.fn()} />)
  submit()
  const signal = fetchAsk.mock.lastCall?.[1]?.signal
  chooseOurs()
  expect(signal?.aborted).toBe(true)

  submit()
  expectRequest('first', 'ours')
  expect(await screen.findByText('Model: reported-local-id')).toBeVisible()
  await act(async () => { resolveFirst(Response.json(result)) })
  expect(screen.queryByText('Model: backend-model-id')).toBeNull()
  expect(screen.getByText('Model: reported-local-id')).toBeVisible()
})

it('US-10-T-4 AC5 keeps the existing interface and request when selection is disabled', async () => {
  vi.stubEnv('VITE_ASK_MODEL_SELECTION', 'false')
  fetchAsk.mockResolvedValueOnce(Response.json(result))
  render(<AskPanel fileId="first" onRevealLine={vi.fn()} />)

  expect(screen.queryByLabelText('Query model')).toBeNull()
  submit()
  expectRequest('first')
  expect(await screen.findByText(result.answer)).toBeVisible()
})
