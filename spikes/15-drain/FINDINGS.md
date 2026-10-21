# Drain3 HDFS spike

## Method

- Ran Drain3 0.9.11 on the first 100,000 raw lines of Loghub HDFS_v1.
- Input: `data/samples/hdfs_100k.log` (13 MB, no blank lines, SHA-256
  `96cb9b6e43519dd84056542f80724455387f37edf313469404da0547d11f17a6`).
- Used Drain3's standard settings explicitly: similarity threshold 0.4, depth 4,
  100 maximum children, numeric-token parameterization enabled, and no masks.
- Command: `.venv/bin/python run_experiment.py --top 40`.

## Result

Drain3 processed all 100,000 lines in about 0.34 seconds and produced **21
templates**. The five largest templates covered 98,287 lines. They represented
block receipt, block-map updates, packet-responder receipt and termination, and
block allocation. Four templates were singletons.

## Problems observed

- Including the HDFS header can cause false merging. One two-line cluster merged
  a `dfs.DataNode` transfer message with a `dfs.FSNamesystem` replication
  request because their timestamp, PID, token count, and several message tokens
  matched.
- Variable-length destination lists split the same logical event. Replication
  requests and transfer-thread messages each formed separate clusters for one
  destination versus two destinations.
- Exception details also split one logical `writeBlock ... received exception`
  event into separate templates for `SocketTimeoutException`, `Could not read
  from stream`, and `Connection reset by peer`.
- Raw headers leak sample-specific constants into templates. The date stayed
  literal because this sample covers one day, and PIDs 13 and 19 stayed literal
  in some low-volume templates.

Loghub publishes 29 event templates for the complete 11.2-million-line HDFS_v1
dataset. That number is context rather than a direct accuracy comparison because
this experiment only used the first 100,000 lines.

## Recommendation

Keep issue #24's deterministic regex parser for timestamp, PID, level,
component, message, and block IDs. Drain3 is fast enough to consider later for
clustering the already-extracted `message` field, but it should not replace the
field parser. A production template-mining experiment should mask block IDs,
network addresses, and paths, then validate tuning against Loghub's labeled
templates, especially for variable-length lists and exception messages.
