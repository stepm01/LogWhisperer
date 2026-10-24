# Data splits

One JSON file per dataset split, for example `hdfs_v1.json`, listing which examples are in train, validation and test, plus the seed used.

- For large datasets the file can describe the split instead of listing every example: a seeded hash rule, plus the count and a SHA-256 checksum of the sorted IDs for each part. `hdfs_v1.json` works this way (575k blocks would be about 15 MB); check yours against the checksums.
- Create a split once and never edit it after anyone has trained on it.
- Need a different split? Make a new version (`hdfs_v2.json`).
- The raw datasets themselves are not stored in Git. Download them from [Loghub](https://github.com/logpai/loghub) into `data/raw/` (git-ignored).
