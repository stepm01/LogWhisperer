---
id: US-8-T-1
story: US-8
sprint: 4
assignee: Andre Ballesteros
estimate_hours: 3
---

# Parse BGL log lines into fields

## Description
This task serves US-8 (detect anomalies in a second log format; GitHub #8,
task #141). It lets one upload contain HDFS, BGL, or unknown-format text,
detects that format once, and represents parsed BGL lines with the existing
`ParsedLine` contract so they can be indexed and browsed.

Out of scope: matching BGL messages to the 120 canonical event templates
(US-8-T-2, #142), training or choosing a BGL anomaly model (#144), changing
the scoring pipeline for BGL (#145), BGL-specific frontend wording and screens
(#146), and committing the ignored Loghub datasets or demo sample (#139).

## Specs
- `backend/app/parsing/bgl.py` parses the agreed BGL format:
  `epoch date node time node-repeat type component level message`. The
  timestamp comes from `time`, is treated as UTC in the same stored form as
  HDFS, and retains microseconds. `pid` is `None`, `level` is uppercase,
  `component` and `message` keep their parsed values, and `raw` always keeps
  the complete original line without its line ending.
- A Loghub label token may appear before `epoch`. The parser ignores it for
  every field and never copies it into `message`, `block_ids`, or model input;
  `raw` still keeps the original labeled text.
- A parsed BGL line stores exactly `bgl_node_<Node>` in `block_ids`, using the
  first node field. Until #142, BGL `event_id` is `None`. An invalid BGL line
  returns the same unparsed `ParsedLine` fallback as HDFS.
- Upload format detection examines at most the first 20 nonblank physical
  lines. Each candidate is probed with both field parsers; the format with more
  successful parses wins. No successful parse or a tie is `unknown`. The
  selected parser is then used for every physical line in the file, including
  the probe lines. An `unknown` upload keeps every line as unparsed.
- `POST /api/logs/upload` adds `format`, whose value is exactly `hdfs`, `bgl`,
  or `unknown`. Existing upload statistics, size/extension errors, UUIDs,
  dependency injection, score-before-write ordering, and HDFS output remain
  unchanged.
- The frontend `UploadResponse` type includes the same `format` union so #146
  can use it without changing this contract.
- The repeated `block_id` query parameter and the summary path accept either
  `blk_-?\d+` or `bgl_node_[A-Z0-9][A-Z0-9:_-]{0,63}`. Invalid values return
  `400 {"detail":"block_id must be an HDFS block or BGL node ID."}`. The logs,
  histogram, and summary endpoints share this validation; their other behavior
  does not change.
- `AGENTS.md` records the accepted BGL line, upload-format, unit-ID, and
  validation contracts in the same pull request.

## Requirements
- Preserve the `ParsedLine`, `LogLine`, OpenSearch mappings, anomaly scoring
  interfaces, and every HDFS contract in `AGENTS.md`.
- Use Python's standard library and the existing Pydantic/FastAPI stack; add no
  dependency and no runtime Drain clustering.
- Tests use small repository fixtures and fakes. CI must not require
  OpenSearch, a model file, an API key, or the ignored Loghub datasets.
- Every acceptance criterion has at least one committed test whose name starts
  with `test_US_8_T_1_` in Python or `US-8-T-1` in TypeScript.

## Acceptance criteria
1. A valid BGL line is returned as a parsed `ParsedLine` with the exact
   timestamp (including microseconds), `pid=None`, uppercase level, component,
   message, original raw text, and one `bgl_node_<Node>` unit ID.
2. A label-prefixed BGL line produces the same parsed fields and unit ID as its
   unlabeled form, while its original label remains only in `raw`; malformed
   BGL text is preserved as an unparsed line.
3. One upload detects BGL, HDFS, or unknown from the first 20 nonblank lines,
   applies only the chosen parser to every line, and returns the detected
   `format`; unknown uploads index every line as unparsed.
4. Existing HDFS parser and upload behavior remains unchanged apart from the
   additive `format: "hdfs"` response field.
5. Logs, histogram, and summary validation accepts the agreed BGL node IDs and
   existing HDFS block IDs, and rejects every other form with the agreed error.
