"""Tests for make_bgl_sample.py on a tiny made-up BGL log (no real data needed)."""

import csv
import hashlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import make_bgl_sample as bgl

NODE = "R02-M1-N0-C:J12-U11"


def bgl_line(number: int, label: str = "-") -> str:
    """A line in Loghub's layout: label, epoch, date, node, time, node, type, component, level, message."""
    return (
        f"{label} {1117838570 + number} 2005.06.03 {NODE} "
        f"2005-06-03-15.42.50.{number:06d} {NODE} RAS KERNEL INFO message {number}\n"
    )


def write_log(path: Path, labels: list[str]) -> list[str]:
    lines = [bgl_line(n, label) for n, label in enumerate(labels)]
    path.write_text("".join(lines))
    return lines


def read_labels(path: Path) -> list[tuple[int, str]]:
    with path.open(newline="") as file:
        return [(int(row["line_no"]), row["label"]) for row in csv.DictReader(file)]


@pytest.fixture
def source(tmp_path: Path) -> tuple[Path, list[str], list[str]]:
    # 20 lines: normal, then alerts of several kinds from line 12 on.
    labels = ["-"] * 12 + ["KERNDTLB", "-", "APPSEV", "KERNSTOR", "-", "KERNDTLB", "-", "-"]
    log = tmp_path / "BGL.log"
    return log, labels, write_log(log, labels)


def build(source_log: Path, tmp_path: Path, start: int, lines: int) -> bgl.Sample:
    return bgl.write_sample(source_log, start, lines, tmp_path / "out.log", tmp_path / "out.csv")


# The uploaded log has no label column and is otherwise untouched.


def test_the_label_column_is_removed_and_the_rest_of_the_line_is_unchanged(
    source, tmp_path: Path
) -> None:
    log, labels, original = source

    build(log, tmp_path, start=10, lines=6)

    written = (tmp_path / "out.log").read_text().splitlines(keepends=True)
    assert written == [line.split(" ", 1)[1] for line in original[10:16]]
    assert all(not line.startswith(("-", "KERN", "APP")) for line in written)
    assert all(line.split(" ", 1)[0].isdigit() for line in written)  # starts at the epoch


def test_a_label_never_appears_anywhere_in_the_uploaded_file(source, tmp_path: Path) -> None:
    log, labels, _ = source

    build(log, tmp_path, start=0, lines=20)

    uploaded = (tmp_path / "out.log").read_text()
    for label in {"KERNDTLB", "APPSEV", "KERNSTOR"}:
        assert label not in uploaded


# The labels file lines up with the uploaded file.


def test_line_numbers_in_the_labels_match_the_uploaded_lines(source, tmp_path: Path) -> None:
    log, labels, _ = source

    build(log, tmp_path, start=10, lines=8)

    rows = read_labels(tmp_path / "out.csv")
    assert [number for number, _ in rows] == list(range(1, 9))  # 1-based, like line_no
    assert [label for _, label in rows] == labels[10:18]  # normal lines are kept as "-"
    uploaded = (tmp_path / "out.log").read_text().splitlines()
    assert len(uploaded) == len(rows)
    assert (tmp_path / "out.csv").read_text().splitlines()[0] == "line_no,label"


def test_the_summary_counts_alerts_and_categories(source, tmp_path: Path) -> None:
    log, labels, _ = source

    sample = build(log, tmp_path, start=10, lines=10)

    assert sample.lines == 10
    assert sample.alerts == 4
    assert sample.categories == {"KERNDTLB": 2, "APPSEV": 1, "KERNSTOR": 1}
    assert sample.start == 10


# Same input, same bytes.


def test_the_output_is_identical_every_run_and_the_hashes_match_the_files(
    source, tmp_path: Path
) -> None:
    log, _, _ = source

    first = build(log, tmp_path, start=5, lines=12)
    first_bytes = ((tmp_path / "out.log").read_bytes(), (tmp_path / "out.csv").read_bytes())
    second = build(log, tmp_path, start=5, lines=12)

    assert first == second
    assert ((tmp_path / "out.log").read_bytes(), (tmp_path / "out.csv").read_bytes()) == first_bytes
    assert first.log_sha256 == hashlib.sha256(first_bytes[0]).hexdigest()
    assert first.labels_sha256 == hashlib.sha256(first_bytes[1]).hexdigest()


# Choosing the slice.


def test_choose_start_takes_the_window_with_the_most_alert_categories(tmp_path: Path) -> None:
    # Blocks of 4 lines. Window = 2 blocks. Block 0-1: one category; 2-3: three; 4-5: two.
    labels = (
        ["-", "-", "A", "A"] + ["A", "-", "-", "-"]
        + ["-", "B", "C", "-"] + ["A", "-", "-", "-"]
        + ["B", "B", "-", "-"] + ["-", "-", "-", "-"]
    )
    log = tmp_path / "BGL.log"
    write_log(log, labels)

    # Windows start at line 0 {A}, 4 {A,B,C}, 8 {A,B,C}, 12 {A,B}, 16 {B}; ties go to the earliest.
    assert bgl.choose_start(log, lines=8, step=4) == 4


def test_choose_start_prefers_the_earlier_window_on_a_tie(tmp_path: Path) -> None:
    log = tmp_path / "BGL.log"
    write_log(log, ["A", "-", "-", "-", "A", "-", "-", "-", "A", "-", "-", "-"])

    assert bgl.choose_start(log, lines=4, step=4) == 0


def test_choose_start_fails_when_the_file_is_shorter_than_one_window(tmp_path: Path) -> None:
    log = tmp_path / "BGL.log"
    write_log(log, ["-", "A", "-"])

    with pytest.raises(ValueError, match="only 3 lines"):
        bgl.choose_start(log, lines=8, step=4)


# Bad input.


def test_asking_for_more_lines_than_the_file_has_is_an_error(source, tmp_path: Path) -> None:
    log, _, _ = source

    with pytest.raises(ValueError, match="only 20 lines"):
        build(log, tmp_path, start=15, lines=10)


def test_a_line_with_no_label_column_is_an_error_naming_its_line_number(tmp_path: Path) -> None:
    log = tmp_path / "BGL.log"
    log.write_text(bgl_line(0) + "nolabelcolumn\n" + bgl_line(2))

    with pytest.raises(ValueError, match="line 2"):
        build(log, tmp_path, start=0, lines=3)


def test_a_last_line_without_a_newline_still_ends_with_one(tmp_path: Path) -> None:
    log = tmp_path / "BGL.log"
    log.write_text(bgl_line(0) + bgl_line(1).rstrip("\n"))

    build(log, tmp_path, start=0, lines=2)

    assert (tmp_path / "out.log").read_text().endswith("message 1\n")


# The command line.


def test_main_writes_both_files_and_prints_their_hashes(
    source, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    log, labels, _ = source
    data_dir = tmp_path / "BGL"
    data_dir.mkdir()
    (data_dir / "BGL.log").write_bytes(log.read_bytes())
    out_dir = tmp_path / "samples"

    bgl.main(
        ["--data-dir", str(data_dir), "--out-dir", str(out_dir), "--lines", "8", "--step", "4"]
    )

    assert (out_dir / "bgl_demo.log").exists()
    assert (out_dir / "bgl_demo_labels.csv").exists()
    printed = capsys.readouterr().out
    log_hash = hashlib.sha256((out_dir / "bgl_demo.log").read_bytes()).hexdigest()
    assert log_hash in printed
    assert "bgl_demo_labels.csv" in printed


def test_main_stops_with_a_clear_message_when_the_dataset_is_missing(tmp_path: Path) -> None:
    with pytest.raises(SystemExit) as exit_info:
        bgl.main(["--data-dir", str(tmp_path / "nope"), "--out-dir", str(tmp_path)])

    assert "BGL.log" in str(exit_info.value)
