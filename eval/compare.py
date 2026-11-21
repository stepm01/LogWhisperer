"""Compare our fine-tuned model with the API model on the evaluation set (#154).

    python -m eval.compare --api <details.json> --ours <details.json> \
        --gpu-dollars-per-hour 0.34

Reads one details file written by ``eval.run`` for each model and reports
accuracy (overall and per answer type), average seconds per answer and cost per
100 questions. The API model's cost comes from the token counts in its run; ours
is GPU price divided by throughput, because our model runs on a rented GPU
instead of a paid API. The table is printed and written to docs/results.md.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path

from eval.run import RESULTS_MD, Outcome, summarize

SECTION = "## Our model vs the API model"
NEXT_SECTION = "## GPU spending"
UNKNOWN = "unknown"


def seconds(value: float) -> str:
    """Seconds per answer; more decimals under a second, so a fast model shows."""
    return f"{value:.2f} s" if value < 1 else f"{value:.1f} s"


@dataclass(frozen=True)
class Run:
    """One model's run, read back from its details file."""

    label: str
    path: Path
    model: str
    outcomes: list[Outcome]
    cost_per_100: str
    how_cost: str

    @property
    def question_ids(self) -> list[str]:
        return [outcome.id for outcome in self.outcomes]


class CompareError(Exception):
    """Something is wrong with the runs, so no comparison is written."""


def load_run(path: Path, requested_model: str) -> tuple[list[Outcome], str]:
    """The run's outcomes and its model name, checked against the option given."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise CompareError(f"{path} does not exist.") from None
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise CompareError(f"{path} is not a JSON details file.") from None
    try:
        outcomes = [Outcome(**outcome) for outcome in data["outcomes"]]
    except (KeyError, TypeError):
        raise CompareError(f"{path} is not a details file from eval.run.") from None
    if not outcomes:
        raise CompareError(f"{path} has no answers.")

    # Runs recorded before US-10-T-5 have no "run" block; accept those.
    recorded = (data.get("run") or {}).get("requested_model")
    if recorded is not None and recorded != requested_model:
        raise CompareError(
            f"{path} is a --model {recorded} run, but was given as --{requested_model}."
        )
    models = sorted({outcome.model for outcome in outcomes if outcome.model})
    return outcomes, "+".join(models) or requested_model


def api_cost_per_100(outcomes: list[Outcome]) -> str:
    """Cost of 100 questions from the run's token counts, or "unknown"."""
    summary = summarize(outcomes)
    if summary.total_cost_usd is None:
        return UNKNOWN
    return f"${summary.total_cost_usd / summary.total * 100:.3f}"


def gpu_cost_per_100(outcomes: list[Outcome], dollars_per_hour: float) -> str:
    """GPU price divided by throughput: dollars/hour x seconds per answer x 100."""
    summary = summarize(outcomes)
    return f"${dollars_per_hour * summary.avg_seconds / 3600 * 100:.3f}"


def build_runs(
    api_path: Path, ours_path: Path, dollars_per_hour: float
) -> tuple[Run, Run]:
    """Both runs, once they agree on the questions they answered."""
    if dollars_per_hour <= 0:
        raise CompareError("--gpu-dollars-per-hour must be greater than 0.")
    api_outcomes, api_model = load_run(api_path, "api")
    ours_outcomes, ours_model = load_run(ours_path, "ours")
    api = Run(
        label="API model",
        path=api_path,
        model=api_model,
        outcomes=api_outcomes,
        cost_per_100=api_cost_per_100(api_outcomes),
        how_cost="from the run's token counts and PRICES in eval/run.py",
    )
    ours_seconds = summarize(ours_outcomes).avg_seconds
    ours = Run(
        label="Our model",
        path=ours_path,
        model=ours_model,
        outcomes=ours_outcomes,
        cost_per_100=gpu_cost_per_100(ours_outcomes, dollars_per_hour),
        how_cost=(
            f"${dollars_per_hour:.2f}/GPU hour x {seconds(ours_seconds)} per answer "
            f"/ 3600 x 100"
        ),
    )
    if sorted(api.question_ids) != sorted(ours.question_ids):
        raise CompareError(
            "The two runs answered different questions; compare runs of the same set."
        )
    return api, ours


def answer_types(runs: tuple[Run, ...]) -> list[str]:
    return sorted({outcome.answer_type for run in runs for outcome in run.outcomes})


def row_cells(run: Run, types: list[str]) -> list[str]:
    """One table row: the model, its file, accuracy, per type, time and cost."""
    summary = summarize(run.outcomes)
    return [
        f"{run.label} (`{run.model}`)",
        f"`{run.path.name}`",
        f"{summary.correct}/{summary.total} ({summary.accuracy:.0%})",
        *[summary.by_type.get(kind, "—") for kind in types],
        seconds(summary.avg_seconds),
        run.cost_per_100,
    ]


def format_table(runs: tuple[Run, ...]) -> str:
    """The Markdown table, one row per model."""
    types = answer_types(runs)
    header = [
        "Model",
        "Details file",
        "Accuracy",
        *types,
        "Avg. time per answer",
        "Cost per 100 questions",
    ]
    lines = [
        "| " + " | ".join(header) + " |",
        "|" + "---|" * len(header),
    ]
    lines += ["| " + " | ".join(row_cells(run, types)) + " |" for run in runs]
    return "\n".join(lines)


def section_text(runs: tuple[Run, ...]) -> str:
    """The whole results.md section, ending with how each cost was computed."""
    costs = "\n".join(f"- {run.label} cost: {run.how_cost}." for run in runs)
    return f"{SECTION}\n\n{format_table(runs)}\n\nHow cost per 100 questions was computed:\n\n{costs}\n"


def update_results(text: str, section: str) -> str:
    """Put the section before "GPU spending", replacing an earlier one."""
    lines = text.splitlines()
    try:
        start = next(i for i, line in enumerate(lines) if line.startswith(SECTION))
        end = next(
            (i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")),
            len(lines),
        )
    except StopIteration:
        start = next(
            (i for i, line in enumerate(lines) if line.startswith(NEXT_SECTION)),
            len(lines),
        )
        end = start
    return "\n".join(lines[:start] + section.splitlines() + [""] + lines[end:]) + "\n"


def main(argv: list[str] | None = None, *, results_md: Path = RESULTS_MD) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--api", type=Path, required=True, help="API model run")
    parser.add_argument("--ours", type=Path, required=True, help="our model's run")
    parser.add_argument(
        "--gpu-dollars-per-hour",
        type=float,
        required=True,
        help="what the GPU our model runs on costs per hour",
    )
    args = parser.parse_args(argv)
    try:
        runs = build_runs(args.api, args.ours, args.gpu_dollars_per_hour)
    except CompareError as error:
        print(error)
        return 1
    section = section_text(runs)
    print(section)
    results_md.write_text(
        update_results(results_md.read_text(encoding="utf-8"), section),
        encoding="utf-8",
    )
    print(f"wrote {SECTION} to {results_md}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
