# Scripts

Data scripts. Run them from the repo root. Everything they write goes under `data/`, which Git ignores.

## `make_demo_sample.py`: demo sample (#57)

Writes a sample of HDFS_v1 for demos, where filters and anomaly flags have something to show. The first 100k lines of the real log are all INFO, so they don't work for this.

**Needs:** Python 3.11+ (standard library only) and HDFS_v1 unzipped into `data/raw/HDFS_v1/` (`HDFS.log` and `preprocessed/anomaly_label.csv`, from [Loghub on Zenodo](https://zenodo.org/records/8196385)).

```bash
python3 scripts/make_demo_sample.py
```

It takes about 20 seconds and writes:

| File | Contents |
|---|---|
| `data/samples/hdfs_demo.log` | About 100k lines (13 MB), ready to upload |
| `data/samples/hdfs_demo_labels.csv` | One row per block in the sample: `BlockId`, `Label` (`Anomaly` or `Normal`, as in Loghub), `Lines`, `WarnLines` |

**How it picks lines:**
- Only blocks from the **test** part of `training/splits/hdfs_v1.json`, so a model is never demoed on data it trained on. The script rebuilds the split and stops if it doesn't match the split file's counts and checksum.
- Whole blocks, so each block's sequence of events stays intact. Lines keep their original order.
- 150 labelled anomalous blocks, then random normal blocks until the sample reaches 100k lines. About a quarter of normal blocks contain WARN lines, so WARN lines come along with them.

With the defaults the result is 100,001 lines (3,371 WARN) from 5,131 blocks, 150 of them anomalous, covering 2008-11-09 20:35 to 2008-11-11 11:13. The same inputs and seed always give the same files.

**Options:** `--target-lines`, `--anomalies`, `--seed`, `--data-dir`, `--split`, `--out-dir` (see `--help`).

**Tests:** CI runs these (the "Eval and scripts" job, with `eval/tests`). To run them yourself, use the backend's virtual environment:

```bash
backend/.venv/bin/pytest scripts/tests
```
