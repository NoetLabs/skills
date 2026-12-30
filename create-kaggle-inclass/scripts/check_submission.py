#!/usr/bin/env python3
"""Validate a submission and optionally score it against the private MCC solution."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd
from sklearn.metrics import matthews_corrcoef

from _common import is_mcc, load_config, read_table


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, required=True)
    parser.add_argument("--submission", type=Path, required=True)
    parser.add_argument("--score", action="store_true", help="Also score with the private solution.")
    parser.add_argument(
        "--allow-mcc-reference",
        action="store_true",
        help="Allow local MCC reference output for a non-MCC competition metric.",
    )
    args = parser.parse_args()

    project = args.project.resolve()
    config = load_config(project)
    data = config["data"]
    id_column = data["id_column"]
    target = data["target_column"]
    usage = data["usage_column"]
    submission = pd.read_csv(args.submission)
    sample = read_table(project / "data/public" / data["sample_submission"])

    if list(submission.columns) != [id_column, target]:
        raise ValueError(f"Submission columns must be exactly [{id_column}, {target}].")
    if submission[id_column].isna().any() or submission[id_column].duplicated().any():
        raise ValueError("Submission IDs must be non-null and unique.")
    if len(submission) != len(sample) or set(submission[id_column]) != set(sample[id_column]):
        raise ValueError("Submission IDs do not exactly match sample submission.")
    labels = pd.to_numeric(submission[target], errors="coerce")
    if labels.isna().any() or not set(labels.unique()).issubset({0, 1}):
        raise ValueError("Submission labels must be binary 0/1 and non-null.")
    print(f"Submission valid: {len(submission)} rows.")

    if args.score:
        if not is_mcc(config) and not args.allow_mcc_reference:
            raise ValueError(
                "check_submission.py only supports local MCC scoring; "
                "configured metric is not MCC. Use --allow-mcc-reference "
                "to print an explicitly non-official MCC reference."
            )
        if not is_mcc(config):
            print("WARNING: local MCC reference only; official metric is not MCC.")
        solution = read_table(project / "data/private" / data["solution"])
        aligned = submission.set_index(id_column).loc[solution[id_column], target].to_numpy()
        splits = ["All"]
        if usage in solution.columns:
            splits = ["Public", "Private", "All"]
        for split in splits:
            mask = (
                solution[usage].eq(split).to_numpy()
                if split != "All"
                else pd.Series(True, index=solution.index).to_numpy()
            )
            score = float(matthews_corrcoef(solution.loc[mask, target], aligned[mask]))
            print(f"MCC ({split}): {score:.6f}")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, FileNotFoundError, OSError) as exc:
        print(f"Submission check failed: {exc}", file=sys.stderr)
        sys.exit(1)
