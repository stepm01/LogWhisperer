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

## `make_bgl_sample.py`: BGL demo sample (#139)

Writes the BGL files everyone builds and tests Story 8 on, the way `hdfs_demo.log` works for HDFS. Loghub's BGL (Blue Gene/L supercomputer logs, 4,747,963 lines) starts every line with a **label**: `-` for a normal line, otherwise an alert category. A real system doesn't write that column and it gives the answer away, so the script splits it off.

**Needs:** Python 3.11+ (standard library only) and BGL unzipped into `data/raw/BGL/`:

```bash
mkdir -p data/raw/BGL && cd data/raw/BGL
curl -L -o BGL.zip "https://zenodo.org/records/8196385/files/BGL.zip?download=1"   # 57.5 MB
md5 -q BGL.zip          # macOS; on Linux: md5sum BGL.zip. Expect 4452953c470f2d95fcb32d5f6e733f7a
unzip BGL.zip           # BGL.log is 743 MB
cd ../../..
```

```bash
python3 scripts/make_bgl_sample.py
```

It takes about a second and writes:

| File | Contents | SHA-256 |
|---|---|---|
| `data/samples/bgl_demo.log` | 100,000 lines (17.6 MB) **without** the label column: this is what users upload | `22ded835cd2225a2e6ac27cce853bb656c5bf93e30e425e939fdb4dae2e5456e` |
| `data/samples/bgl_demo_labels.csv` | `line_no,label`, one row per line of `bgl_demo.log` (`-` for normal, else the alert category). For training and evaluation only | `37c6d9d513d7b4e3489c6fc5fd984ffa585375059ac211267258f89dca3b436d` |

If your hashes differ, the input or the options differ (check `BGL.zip`'s MD5 first). The same inputs and options always give byte-identical files.

**How it picks lines:**
- One contiguous slice, so lines stay in their original order and each node's sequence stays intact.
- The 100,000-line window with the **most distinct alert categories**, tried every 10,000 lines (the earliest wins a tie). With the defaults that is lines 4,180,001 to 4,280,000 of `BGL.log` (2005-11-10 to 2005-11-24): 14,793 alert lines (14.8%) in 21 of the 41 categories. The first 100,000 lines of BGL have only 4, so they don't show much.
- `line_no` in the labels file is the 1-based line of `bgl_demo.log`, the same number the app assigns when you upload it.
- A label belongs to a **line**. The app scores one unit per node (Spike #140), so mark a node anomalous when any of its lines has a label other than `-`.

**What the app makes of it** (the BGL parser, US-8-T-1): format detected as `bgl`; 99,988 of 100,000 lines parse into 7,047 node units. The other 12 lines are real Loghub lines whose node field is `-` (for example "Kill job 48960 timed out. Block freed."). They are labeled normal and stay unparsed.

**Options:** `--lines`, `--step`, `--start` (a 0-based line offset, to take a specific slice instead), `--data-dir`, `--out-dir` (see `--help`). Other options give different hashes.

**Tests:** `scripts/tests/test_make_bgl_sample.py`, on a tiny made-up file. Run them with the backend's virtual environment:

```bash
backend/.venv/bin/pytest scripts/tests
```
