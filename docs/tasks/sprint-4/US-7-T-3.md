---
id: US-7-T-3
story: US-7
sprint: 4
assignee: Andre Ballesteros
estimate_hours: 4
---

# Explain a block with cited log lines

## Description
This Sprint 3 carry-over serves US-7 (GitHub #7, task #109). An on-call engineer can request a checked summary from the Unusual blocks panel and jump to the lines it cites.

## Specs
- Each row in `AnomalyPanel` has an Explain button that loads its summary on demand and shows progress for that row.
- The frontend uses GET /api/anomalies/{block_id}/summary with the active file ID. A summarized response shows each sentence and its cited line numbers.
- Insufficient evidence and a 502 model outage each have distinct messages. Failed requests can be retried.
- Citations use the existing evidence navigation in `LogsPage` to open and highlight the cited line, clearing filters that could hide it.

## Requirements
- Use the existing summary API contract and frontend test runner. Tests mock requests and need no OpenSearch or language model.
- Keep summary state tied to the relevant file and block. Explain and citation controls are independent of block selection.

## Acceptance criteria
1. Clicking Explain requests the selected row's summary for the current file, shows loading, and renders its sentences and citations on that row.
2. An insufficient-evidence response shows the corresponding message.
3. A model outage shows an unavailable message and allows a retry.
4. Clicking a citation with filters active opens the correct log page and highlights the cited line.
