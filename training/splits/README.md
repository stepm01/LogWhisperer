# Data splits

One JSON file per dataset split, for example `hdfs_v1.json`, listing which examples are in train, validation and test, plus the seed used.

- For large datasets the file can describe the split instead of listing every example: a seeded hash rule, plus the count and a SHA-256 checksum of the sorted IDs for each part. `hdfs_v1.json` works this way (575k blocks would be about 15 MB); check yours against the checksums.
- Create a split once and never edit it after anyone has trained on it.
- Need a different split? Make a new version (`hdfs_v2.json`).
- `hdfs_v2.json` is the **chronological** HDFS split: blocks ordered by the time of their first log line, earliest 60% train, next 20% validation, latest 20% test. It exists because a random split is too easy (a lookup rule scores F1 0.990 on `hdfs_v1`). Unlike v1 it can't be recomputed from a block ID, so training code should call `load_hdfs_v2_parts()` in `hdfs_v2.py`. It rebuilds the parts from the dataset and fails if they differ from the checksums in the JSON. The test part has a lower anomaly rate (1.5%) than train (3.2%), so compare v2 scores with v1 scores carefully.
- `bgl_v1.json` is the **chronological** BGL split (#144). The app scores one unit per node within an upload (Spike 5, #140), so `BGL.log` is cut into 48 upload-sized pieces of 100,000 consecutive lines (the last has 47,963). Each node within a piece is one unit, anomalous when any of its lines has a Loghub label other than `-`. Pieces 0–28 (lines 1–2,900,000) are train, 29–38 validation and 39–47 test. The BGL demo sample (lines 4,180,001–4,280,000) is in test. `load_bgl_v1_parts()` in `training/bgl.py` rebuilds the parts with the app's parser and fails if their counts or checksums differ.
- The raw datasets themselves are not stored in Git. Download them from [Loghub](https://github.com/logpai/loghub) into `data/raw/` (git-ignored).
