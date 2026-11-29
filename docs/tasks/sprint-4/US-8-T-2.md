---
id: US-8-T-2
story: US-8
sprint: 4
assignee: Austin Lien
estimate_hours: 3
---

# Assign stable event IDs to parsed BGL messages

## Description
Serves US-8 (detect anomalies in a second log format; GitHub #8, task #142).
Assign BGL messages stable canonical event IDs so the detector can consume
their ordered event sequences. Preserve HDFS's existing E1-E29 results and
all parsed/raw fields. The draft was prepared on November 20, 2026 and
finalized on November 21, 2026, before implementation and its spec-only commit.

The merged #140 spike recommends Loghub's 120 canonical BGL templates.
#141's parser merged in PR #172 and currently returns `event_id=None` on
parsed BGL lines. Integration uses its reviewed `parse_bgl_line` / file-format
selection interfaces on current main.

Out of scope: BGL model training/scoring (#144/#145), unit grouping or naming
changes, frontend screens (#146), changing HDFS matching, runtime Drain,
backfilling old uploads, and unrelated query/model work.

**Event namespace:** use `B1` through `B120`, where Loghub `E<n>` maps exactly
to `B<n>`, as in Austin's approved plan. Document this mapping in AGENTS.md
and the PR for downstream BGL model consumers (#144/#145). Keep the PR draft
pending teammate confirmation and final demo measurements.

## Specs
- Add `backend/app/parsing/bgl_templates.py`: the 120 fixed parser definitions
  from Loghub commit `dd61d0952749ee7963bde24220d1be5ede023033`, with source
  attribution, the catalog SHA-256
  `fe156be23d4401ffeb57f15893127cbcdd59805b53e5195f3504cb7a3bf81f0a`,
  and the agreed one-to-one event-ID mapping. The catalog is parser metadata;
  the full sample, structured benchmark and labels stay ignored under data/.
- Add `backend/app/parsing/bgl_events.py` with `BglEventMatcher` exposing
  `match(message: str) -> str | None` and `event_ids: list[str]`. Reuse the
  existing `EventMatcher` custom-template interface, adapting Loghub `<*>`
  placeholders to its wildcard syntax. Its regexes compile on construction.
  Literal text is escaped; complete-message matches try more literal templates
  first, deterministically. Canonical wildcards absorb changing numeric/hex,
  node, IP and path spans while preserving fixed literal text and distinctions
  between event types. No labels or node metadata are matching inputs.
- `event_ids` lists the complete BGL namespace in a stable lexicographic order,
  following the existing event-vector convention. That order and namespace are
  documented for #144/#145; do not silently reuse HDFS's event list for BGL.
- Update the merged `backend/app/parsing/bgl.py` to
  instantiate one matcher and assign its result from the parsed `message`.
  Export `BglEventMatcher` from `backend/app/parsing/__init__.py` if needed by
  detector consumers. Existing file-format selection chooses the BGL parser;
  do not add a second format detector or alter the HDFS parser/matcher.
- Parsed but unmatched messages keep `parsed=True` and `event_id=None`.
  Malformed/unparsed lines keep `event_id=None`. Preserve line numbers, raw
  text, microsecond timestamps, pid, levels, components, messages and unit IDs.
  Optional Loghub labels never affect event matching. Re-uploading is needed
  for old indexed documents to acquire IDs; no mapping change is necessary.
- Add small independent fixtures and `backend/tests/test_bgl_events.py` to
  cover numeric/hex/node/IP/path parameters, exact literal punctuation, unknown
  messages and confusable canonical events (especially E30/E32, E53/E54 and
  E101-E105 from the spike). Update/add BGL parser and upload assertions to
  prove IDs reach the injected indexer. Keep HDFS regression tests intact.
- Update the `event_id` and matcher-interface sections of `AGENTS.md` in the
  implementation PR after namespace agreement. Use the parsed-field contract
  in #172 and coordinate edits to bgl.py with Andre; do not change upload or
  HTTP response shapes.
- Run a reproducible local comparison against the pinned ignored `BGL_2k`
  raw and structured files. Report parsed count, assigned-ID coverage and
  canonical-ID agreement independently; a high match count alone cannot prove
  correct IDs. Record the same metrics on #139's `bgl_demo.log` when available,
  using parsed lines as the coverage denominator and no anomaly labels as
  model input. Do not claim demo validation until that sample exists.

## Requirements
- Follow the course workflow: create the
  spec-only first commit on `task/US-8-T-2`, push `US-8-T-2-base`, and only then
  write production code/tests. Never amend, rebase or move the tagged commit.
- No new dependencies or runtime template mining. Reuse Python standard
  library and existing parser/model/indexing contracts. Only approved fixed
  parser definitions and small test fixtures may be committed, never datasets.
- Start from main containing #172 and #169. Keep the task's spec first and
  change only its own file within docs/tasks/. Incorporate later main updates
  with normal merges, preserving the tagged spec commit.
- All new test names start with `test_US_8_T_2_`. Tests use small fixtures and
  fake upload/indexing dependencies; CI needs no dataset, OpenSearch, model or
  API key. An optional full-sample benchmark may skip when ignored data is absent.
- Run `pytest` and `ruff check .` from backend/. Until #114 merges, also run
  eval/scripts tests and ruff from the repository root, as in the kickoff.
- Keep the PR draft while namespace confirmation, parser integration or final
  demo measurements are pending. Require teammate approval and passing CI
  before merging; keep parent Story #8 open.

## Acceptance criteria
1. The bundled catalog has exactly 120 unique, stable BGL IDs, disjoint from
   HDFS E1-E29, and exposes the agreed deterministic event-vector ordering.
2. Independent representative messages with changing numeric, hex, node, IP
   and path values retain their expected canonical BGL IDs; literal regex
   punctuation is matched as literal text.
3. Closely related templates remain distinct, including the connection-error,
   instruction and program-interrupt families highlighted by #140. Unknown
   or empty messages return None instead of a guessed event ID.
4. Parsed BGL lines gain the expected event ID, including a labeled equivalent;
   unmatched parsed lines remain parsed with None, and unparsed lines keep None.
5. Repeated parser calls reuse the compiled matcher and preserve all other
   ParsedLine fields, including original raw text, timestamps and BGL node IDs.
6. A BGL upload passes the assigned event IDs to the injected indexer in line
   order, while HDFS uploads keep their existing canonical IDs and behavior.
7. Small independent fixtures verify canonical-ID agreement, and the local
   ignored-sample benchmark reports both match coverage and ID agreement;
   full-sample checks remain optional in CI. Final demo coverage is reported
   honestly once #139's sample is available.
