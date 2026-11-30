# User guide

LogWhisperer reads a system log, flags what looks unusual, and answers questions about it in plain English. This guide is for someone using the app. To install it, see the [README](../README.md).

Open the app at <http://localhost:5173>. The green dot in the header says "Backend connected" when the server is up.

## 1. Upload a log file

1. On the start page, choose a `.log` or `.txt` file (up to 200 MB) and upload it.
2. LogWhisperer detects the format from the first lines: **HDFS** or **BGL**. A file it doesn't recognize is still shown, with every line as raw text.
3. When the upload finishes, you see how many lines were parsed and how many blocks (HDFS) or nodes (BGL) were flagged. A 100,000-line file takes about 10 seconds.

Try it with `data/samples/hdfs_demo.log` or `data/samples/bgl_demo.log` (see `scripts/README.md`).

Errors you might see:

- "File is empty."
- "Only .log and .txt files are supported."
- "File is larger than 200 MB."
- "The anomaly model is not available." The model file is missing; see the README.

## 2. Browse and filter

The log table shows each line's number, time (UTC), level, component and message. Lines that couldn't be parsed show their raw text.

Above the table:

- **Search:** words in the message or the raw line.
- **Level:** one or more levels. HDFS has INFO, WARN and ERROR; BGL has INFO, WARNING, SEVERE, ERROR, FATAL and FAILURE.
- **From / To (UTC):** a time range.
- **Clear filters** resets them.

Filters combine, and the count shows how many lines match. Filters are kept in the page address, so you can bookmark or share a filtered view.

## 3. See what's unusual

The **Unusual blocks** panel (**Unusual nodes** for BGL) lists what the anomaly model flagged, highest score first.

- **Choose a block or node** to show only its lines in the table. Lines in flagged blocks are marked "⚠ Unusual".
- **Show only flagged:** turn it off to see every scored block.
- **Explain:** writes a short explanation (at most five sentences) of what probably happened. Each sentence ends with links such as "Line 9575"; click one to jump to that line in the table, highlighted. If the lines don't show enough, it says "Not enough evidence to explain this block". The first explanation of a block takes a few seconds; after that it's cached.

The HDFS model judges whole blocks. Files cut in the middle of blocks get more false flags.

## 4. See activity over time

The **Activity over time** chart shows how many lines fall in each time bucket, with separate series for warnings and errors. Markers show where flagged blocks started.

- **Hover over or focus a bucket** to see its counts.
- **Drag across the chart** to filter the table to that time range. With the keyboard, focus the chart, use Left/Right or Home/End to move, press Enter or Space to start and apply a range, and Escape to cancel.
- **Clear range** goes back to the whole file.

Search, level and block filters change the line counts. The flagged markers count every flagged block in the time range.

## 5. Ask a question

Type a question in **Ask about these logs** and press **Ask**. For example:

- "How many ERROR lines are in this file?"
- "How many WARN lines were emitted by dfs.FSDataset?"
- "Which block had the most log lines between 21:00 and 21:10 UTC?"

Every answer shows:

- the **answer**, with the line numbers it is based on;
- the **supporting lines** (up to 20), which you can click to see in the table;
- **Show query:** the search that was actually run;
- the model that answered.

If nothing matches, the answer is "I don't know." instead of a guess. A confirmed count of zero is answered as zero. Questions that can't be turned into a log search are answered with the reason. Questions use only what they say: they don't inherit the table's filters.

Asking needs a Claude API key on the server. Without one you'll see "The language model is unavailable." Everything else still works.

**Query model.** The question box has a **Query model** selector. The API model is the default. **Our fine-tuned model** is a small model we trained to write the search query; the API model still words the answer. It only works while its server runs on the same machine (see the [README](../README.md#ask-with-our-fine-tuned-model-optional)), and it answers about half of our evaluation questions correctly, so use it to compare, not for real incidents.

## 6. Check accuracy

Open **Accuracy** in the header to see the latest evaluation report:

- **Question answering:** the share of evaluation questions answered correctly (currently 64 of 65), broken down by answer type.
- **Anomaly detector:** precision, recall and F1 on held-out test splits.

## Tips

- All times are UTC.
- To start over with another file, use "← Upload another file".
- Re-upload files that were uploaded with an older version to get event IDs and timeline markers.
