"""Run a small, reproducible Drain3 experiment on HDFS log lines."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from importlib.metadata import version
from pathlib import Path
from time import perf_counter

from drain3 import TemplateMiner
from drain3.template_miner_config import TemplateMinerConfig

DEFAULT_SAMPLE = Path(__file__).resolve().parents[2] / "data/samples/hdfs_100k.log"


@dataclass(frozen=True)
class TemplateSummary:
    """A mined template and the number of lines assigned to it."""

    cluster_id: int
    size: int
    template: str


@dataclass(frozen=True)
class ExperimentResult:
    """Aggregate results from one Drain3 run."""

    lines_read: int
    blank_lines: int
    elapsed_seconds: float
    templates: tuple[TemplateSummary, ...]

    @property
    def lines_processed(self) -> int:
        """Return the number of non-blank lines passed to Drain3."""
        return self.lines_read - self.blank_lines

    @property
    def template_count(self) -> int:
        """Return the number of templates mined by Drain3."""
        return len(self.templates)


def build_config() -> TemplateMinerConfig:
    """Return the explicit Drain3 configuration used by this spike."""
    config = TemplateMinerConfig()
    config.profiling_enabled = False
    config.drain_sim_th = 0.4
    config.drain_depth = 4
    config.drain_max_children = 100
    config.drain_max_clusters = None
    config.drain_extra_delimiters = []
    config.parametrize_numeric_tokens = True
    config.masking_instructions = []
    return config


def run_experiment(input_path: Path) -> ExperimentResult:
    """Mine templates from every non-blank line in ``input_path``."""
    if not input_path.is_file():
        raise FileNotFoundError(f"Input file not found: {input_path}")

    miner = TemplateMiner(config=build_config())
    lines_read = 0
    blank_lines = 0
    started_at = perf_counter()

    with input_path.open(encoding="utf-8", errors="replace") as log_file:
        for raw_line in log_file:
            lines_read += 1
            line = raw_line.rstrip("\r\n")
            if not line:
                blank_lines += 1
                continue
            miner.add_log_message(line)

    elapsed_seconds = perf_counter() - started_at
    templates = tuple(
        TemplateSummary(
            cluster_id=cluster.cluster_id,
            size=cluster.size,
            template=cluster.get_template(),
        )
        for cluster in sorted(
            miner.drain.clusters,
            key=lambda cluster: (-cluster.size, cluster.cluster_id),
        )
    )

    return ExperimentResult(
        lines_read=lines_read,
        blank_lines=blank_lines,
        elapsed_seconds=elapsed_seconds,
        templates=templates,
    )


def parse_args() -> argparse.Namespace:
    """Parse command-line options for the experiment."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "input",
        nargs="?",
        type=Path,
        default=DEFAULT_SAMPLE,
        help=f"HDFS log file (default: {DEFAULT_SAMPLE})",
    )
    parser.add_argument(
        "--top",
        type=int,
        default=20,
        help="number of highest-frequency templates to print (default: 20)",
    )
    return parser.parse_args()


def main() -> None:
    """Run the experiment and print a compact summary."""
    args = parse_args()
    if args.top < 0:
        raise SystemExit("--top must be zero or greater")

    result = run_experiment(args.input)
    print(f"input: {args.input.resolve()}")
    print(f"drain3_version: {version('drain3')}")
    print(f"lines_read: {result.lines_read}")
    print(f"lines_processed: {result.lines_processed}")
    print(f"blank_lines: {result.blank_lines}")
    print(f"templates: {result.template_count}")
    print(f"elapsed_seconds: {result.elapsed_seconds:.3f}")
    print("top_templates:")
    for template in result.templates[: args.top]:
        print(
            f"  {template.cluster_id:>3}  {template.size:>6}  "
            f"{template.template}"
        )


if __name__ == "__main__":
    main()
