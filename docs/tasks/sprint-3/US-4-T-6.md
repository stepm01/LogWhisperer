---
id: US-4-T-6
story: US-4
sprint: 3
assignee: Andre Ballesteros
estimate_hours: 5
---

# Ask a question and inspect its cited answer on the log page

## Description
Serves US-4 (ask a plain-English question about an uploaded log; GitHub #4, task #71). On the log page, a user can submit a question, see the backend's answer and supporting log lines, jump from evidence to the cited row in the table, and inspect the guarded OpenSearch query. Until the ask endpoint (#69) merges, the page uses a typed mock with the same confirmed HTTP contract.

**Timing, stated openly:** this task file was written on 2026-11-18, after Sprint 3 ended on 2026-11-15. The team adopted the course-task workflow after the sprint; implementation for this task starts only after this specification and its base tag are created.

Out of scope: generating or validating OpenSearch queries (#67), generating the cited answer (#68), implementing `POST /api/ask` (#69), evaluating answer accuracy (#70), and backend endpoint/guardrail coverage (#72).

## Specs
- **Typed client in `frontend/src/api.ts`:**
  - `askQuestion(fileId: string, question: string, signal?: AbortSignal)` sends `POST /api/ask` with JSON `{ "file_id": fileId, "question": question }` and `Content-Type: application/json`.
  - The response follows #69's confirmed contract: `status` (`"answered"`, `"no_match"`, or `"unsupported"`), `answer`, `query` (an object or `null`), `lines` (at most 20 `LogLine` values), `model`, and `took_ms`.
  - FastAPI error responses use the existing `ApiError` handling. In particular, an empty question may return `400 {"detail": "Question is empty."}` and an unavailable language model may return `502 {"detail": "The language model is unavailable."}`.
- **Question and answer UI in `frontend/src/components/AskPanel.tsx`:**
  - A visible label identifies the question input. Submitting trims surrounding whitespace and does not send a blank question.
  - While a request is running, the submit button is disabled and announces a loading state. A later submission cancels the previous request.
  - A successful response shows `answer`. An `answered` response may have cited lines, or no lines for an exact zero count. `no_match` and `unsupported` show the backend's answer without inventing evidence.
  - Returned evidence shows its line number, timestamp, level, component and message/raw text. Each evidence item has a button that asks the log page to reveal that line.
  - When `query` is not `null`, a collapsed **Show query** control reveals formatted JSON. No query control is rendered for a `null` query.
  - API and network failures show an alert while preserving the entered question so the user can submit it again.
- **Log-page integration in `frontend/src/pages/LogsPage.tsx` and `frontend/src/components/LogTable.tsx`:**
  - `AskPanel` appears on the current file's log page and always uses that route's `fileId`.
  - Choosing an evidence line clears table filters that could hide it, moves to `ceil(line_no / page_size)` in the unfiltered table, and marks that line as the focused evidence row.
  - After the requested page loads, `LogTable` scrolls to and keyboard-focuses the evidence row. Existing unusual-block marks and block filtering continue to work.
- **Temporary exact mock:** `frontend/src/mocks/mockAsk.ts` returns the same response type as `POST /api/ask`, selected by a documented frontend environment flag. It is only for development before #69 merges and never uses an API key.
- **Tests:** `frontend/src/api.test.ts`, `frontend/src/components/AskPanel.test.tsx`, and `frontend/src/pages/LogsPage.test.tsx` use the runner from #125. Every test name starts with `US-4-T-6`.

## Requirements
- The final request, response, nullability and error behavior must match #69 and the `POST /api/ask` contract merged into `AGENTS.md`. If #69 changes the proposal above, update this task file in a later commit before changing the typed client or mock.
- Use the existing browser `fetch` client, `ApiError`, React patterns and shared CSS variables. Add no runtime dependency. Test-only dependencies come from #125 rather than this task.
- Render model-produced answer and log text as plain React text, never as HTML.
- Preserve the existing upload summary, anomaly panel, filters, pagination, block filtering, URL state, light/dark mode and phone-width layout.
- Tests and development mocks require no OpenSearch service, Anthropic API key or network access. Before the task is declared done, manually verify it against the real #69 endpoint on the demo sample and record that check in the pull request.
- Run `npm test`, `npm run lint` and `npm run build` from `frontend/`. Existing frontend tests must continue to pass.

## Acceptance criteria
1. A labeled question form rejects a blank value locally, and a valid submission calls `askQuestion` with the current `fileId` and trimmed question.
2. While a question is being answered, the form exposes a loading state and prevents a duplicate submission; an API or network failure appears as an alert without erasing the question.
3. An `answered` response displays the answer and every returned evidence line, while an exact-zero answered response with no lines displays the answer without fabricating a citation.
4. Activating an evidence line clears filters that could hide it, updates the unfiltered table page, and scrolls to and focuses the matching log-table row after it loads.
5. A non-null guarded query is hidden under **Show query** until expanded and is displayed as formatted JSON; a null query has no query control.
6. `no_match` and `unsupported` responses display the backend-provided answer and do not render evidence that the response did not contain.
7. The typed development mock satisfies the confirmed `POST /api/ask` response contract and lets the complete question-and-answer UI run without a backend or API key.
