#!/usr/bin/env python3
"""Validate public/private competition data and create a versioned manifest."""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any

import numpy as np
import pandas as pd

from _common import (
    Report,
    as_path_list,
    file_record,
    is_mcc,
    load_config,
    read_table,
    safe_relative,
    stable_hash,
    write_json,
)

FORBIDDEN_PUBLIC_NAMES = {
    "solution.csv",
    "perfect_submission.csv",
    "zero_submission.csv",
    "random_submission.csv",
    "generation_metadata.json",
    "verification.json",
}
SENSITIVE_KEYWORDS = ("solution", "usage", "private", "answer", "答案", "隐藏")


def require_columns(frame: pd.DataFrame, columns: list[str], name: str, report: Report) -> None:
    missing = [column for column in columns if column not in frame.columns]
    if missing:
        report.error(
            f"{name}: missing columns {missing}; actual columns are {list(frame.columns)}."
        )


def check_ids(frame: pd.DataFrame, id_column: str, name: str, report: Report) -> None:
    if id_column not in frame.columns:
        return
    if frame[id_column].isna().any():
        report.error(f"{name}: null IDs found.")
    if frame[id_column].duplicated().any():
        report.error(f"{name}: duplicate IDs found.")


def check_binary_labels(frame: pd.DataFrame, target: str, name: str, report: Report) -> None:
    if target not in frame.columns:
        return
    labels = pd.to_numeric(frame[target], errors="coerce")
    if labels.isna().any():
        report.error(f"{name}: target contains missing or non-numeric values.")
        return
    if not np.isfinite(labels).all() or not set(labels.unique()).issubset({0, 1}):
        report.error(f"{name}: target labels must be binary 0/1.")


def compare_ids(
    frame: pd.DataFrame,
    test_ids: list[Any],
    id_column: str,
    name: str,
    report: Report,
) -> None:
    if id_column not in frame.columns:
        return
    ids = frame[id_column].tolist()
    if len(ids) != len(test_ids) or set(ids) != set(test_ids):
        report.error(f"{name}: IDs do not exactly match the test data.")
    elif ids != test_ids:
        report.warning(f"{name}: ID order differs from the test data.")


def validate_project(
    project: Path,
    write_manifest: bool = True,
) -> tuple[Report, dict[str, Any] | None]:
    report = Report()
    project = project.resolve()
    try:
        config = load_config(project)
    except (ValueError, KeyError, TypeError, FileNotFoundError) as exc:
        report.error(str(exc))
        return report, None

    competition = config["competition"]
    data = config["data"]
    public_dir = project / "data/public"
    private_dir = project / "data/private"
    slug = str(competition.get("slug", ""))
    if not slug or slug == "None":
        report.error("competition.slug is required.")
    if data.get("task_type") != "binary":
        report.error("This skill version requires data.task_type: binary.")
    if not public_dir.is_dir() or not private_dir.is_dir():
        missing = [str(path) for path in (public_dir, private_dir) if not path.is_dir()]
        report.error(
            f"Missing data directories: {missing}. Run "
            f"`init_competition.py --target {project}` to create the standard layout."
        )
        return report, None
    if public_dir.is_symlink() or private_dir.is_symlink():
        report.error("data/public and data/private must not be symlinks.")
        return report, None

    try:
        public_files = [safe_relative(item) for item in data.get("public_files", [])]
        train_rels = [
            safe_relative(item) for item in as_path_list(data["train"], "data.train")
        ]
        test_rels = [
            safe_relative(item) for item in as_path_list(data["test"], "data.test")
        ]
        sample_rel = safe_relative(data["sample_submission"])
        solution_rel = safe_relative(data["solution"])
    except (KeyError, ValueError) as exc:
        report.error(f"Invalid data paths: {exc}")
        return report, None

    if len(set(public_files)) != len(public_files):
        report.error("data.public_files contains duplicate entries.")
    required_public = set(train_rels) | set(test_rels) | {sample_rel}
    if not required_public.issubset(set(public_files)):
        report.error("Train, test and sample submission must be in data.public_files.")

    for base_dir, label in ((public_dir, "public"), (private_dir, "private")):
        for path in base_dir.rglob("*"):
            if path.is_symlink():
                report.error(f"Symlinks are not allowed in {label} data: {path}")
    actual_public = {
        PurePosixPath(path.relative_to(public_dir).as_posix())
        for path in public_dir.rglob("*")
        if path.is_file()
    }
    for relative in sorted(set(public_files) - actual_public, key=str):
        report.error(f"Declared public file is missing: {relative}")
    for relative in sorted(actual_public - set(public_files), key=str):
        report.error(f"Unlisted file would be uploaded publicly: {relative}")
    for relative in sorted(actual_public, key=str):
        lower_name = relative.name.lower()
        if lower_name in FORBIDDEN_PUBLIC_NAMES or "answer" in lower_name:
            report.error(f"Potential private answer file in public data: {relative}")

    solution_path = private_dir / Path(*solution_rel.parts)
    if not solution_path.is_file():
        report.error(f"Missing private solution: {solution_path}")
    if report.errors:
        return report, None

    train_frames: list[tuple[str, pd.DataFrame]] = []
    test_frames: list[tuple[str, pd.DataFrame]] = []
    for role, rels, sink in (
        ("train", train_rels, train_frames),
        ("test", test_rels, test_frames),
    ):
        for rel in rels:
            path = public_dir / Path(*rel.parts)
            try:
                frame = read_table(path)
            except Exception as exc:
                report.error(f"Cannot read {role} table {path}: {exc}")
                continue
            sink.append((rel.as_posix(), frame))
            report.note(
                f"{role} {rel.as_posix()}: shape={frame.shape}, columns={list(frame.columns)}"
            )

    sample_path = public_dir / Path(*sample_rel.parts)
    single: dict[str, pd.DataFrame] = {}
    for name, path in (("sample_submission", sample_path), ("solution", solution_path)):
        try:
            single[name] = read_table(path)
        except Exception as exc:
            report.error(f"Cannot read {name} table {path}: {exc}")
            continue
        report.note(
            f"{name} {path.name}: shape={single[name].shape}, "
            f"columns={list(single[name].columns)}"
        )
    if report.errors:
        return report, None

    sample = single["sample_submission"]
    solution = single["solution"]
    id_column = str(data["id_column"])
    target = str(data["target_column"])
    usage = str(data["usage_column"])

    named_frames: list[tuple[str, pd.DataFrame]] = [
        *train_frames,
        *test_frames,
        ("sample_submission", sample),
        ("solution", solution),
    ]
    for name, frame in named_frames:
        if frame.columns.duplicated().any():
            report.error(f"{name}: duplicate column names found.")
    for name, frame in train_frames:
        require_columns(frame, [id_column, target], name, report)
    for name, frame in test_frames:
        require_columns(frame, [id_column], name, report)
    require_columns(sample, [id_column, target], "sample_submission", report)
    require_columns(solution, [id_column, target], "solution", report)
    if report.errors:
        return report, None

    usage_present = usage in solution.columns
    if list(sample.columns) != [id_column, target]:
        report.error(f"sample_submission columns must be exactly [{id_column}, {target}].")
    if usage_present:
        if list(solution.columns) != [id_column, target, usage]:
            report.error(f"solution columns must be exactly [{id_column}, {target}, {usage}].")
    elif list(solution.columns) != [id_column, target]:
        report.error(
            f"solution columns must be [{id_column}, {target}] or "
            f"[{id_column}, {target}, {usage}]."
        )
    for name, frame in test_frames:
        if target in frame.columns:
            report.error(f"{name}: test data must not contain the target column.")

    train_feature_lists = [
        [column for column in frame.columns if column not in (id_column, target)]
        for _, frame in train_frames
    ]
    test_feature_lists = [
        [column for column in frame.columns if column != id_column]
        for _, frame in test_frames
    ]
    base_train_features = train_feature_lists[0]
    base_test_features = test_feature_lists[0]
    for (name, _), columns in zip(train_frames[1:], train_feature_lists[1:]):
        if set(columns) != set(base_train_features):
            report.error(
                f"{name}: feature columns differ from {train_frames[0][0]}: "
                f"{sorted(set(columns) ^ set(base_train_features))}."
            )
    for (name, _), columns in zip(test_frames[1:], test_feature_lists[1:]):
        if set(columns) != set(base_test_features):
            report.error(
                f"{name}: feature columns differ from {test_frames[0][0]}: "
                f"{sorted(set(columns) ^ set(base_test_features))}."
            )
    if set(base_train_features) != set(base_test_features):
        report.error(
            "Train/test feature names differ: "
            f"train-only={sorted(set(base_train_features) - set(base_test_features))}, "
            f"test-only={sorted(set(base_test_features) - set(base_train_features))}."
        )
    elif base_train_features != base_test_features:
        report.warning(
            "Train/test feature order differs; the generated baseline selects test "
            "columns by name."
        )
    if not base_train_features:
        report.error("No model features found.")

    for name, frame in named_frames:
        check_ids(frame, id_column, name, report)
    for role, frames in (("train", train_frames), ("test", test_frames)):
        seen: set[Any] = set()
        duplicated: set[Any] = set()
        for _, frame in frames:
            for value in frame[id_column].tolist():
                if value in seen:
                    duplicated.add(value)
                seen.add(value)
        if duplicated:
            report.error(
                f"{role}: {len(duplicated)} ID(s) appear in more than one file: "
                f"{sorted(duplicated)[:5]}"
            )
    for name, frame in [
        *train_frames,
        ("sample_submission", sample),
        ("solution", solution),
    ]:
        check_binary_labels(frame, target, name, report)
    if report.errors:
        return report, None

    test_ids: list[Any] = []
    for _, frame in test_frames:
        test_ids.extend(frame[id_column].tolist())
    compare_ids(sample, test_ids, id_column, "sample_submission", report)
    compare_ids(solution, test_ids, id_column, "solution", report)

    core_names = {rel.as_posix() for rel in [*train_rels, *test_rels, sample_rel]}
    extra_public = [rel.as_posix() for rel in public_files if rel.as_posix() not in core_names]
    if extra_public:
        notes: list[str] = []
        for relative in extra_public:
            path = public_dir / Path(*PurePosixPath(relative).parts)
            hits: list[str] = []
            try:
                with path.open("r", encoding="utf-8", errors="ignore") as handle:
                    head = handle.read(65536).lower()
                hits = [word for word in SENSITIVE_KEYWORDS if word in head]
            except OSError:
                notes.append(f"{relative} (unreadable)")
                continue
            notes.append(
                f"{relative} ({'mentions ' + ', '.join(hits) if hits else 'no keyword hits'})"
            )
        report.warning(
            "Auxiliary public files need manual confirmation that they contain no "
            f"answers or private split: {'; '.join(notes)}"
        )

    for name, frame in train_frames:
        if frame[target].nunique() != 2:
            report.error(f"{name}: training data must contain both classes.")
        class_counts = pd.to_numeric(frame[target], errors="coerce").value_counts()
        if not class_counts.empty and int(class_counts.min()) < 2:
            report.error(
                f"{name}: each training class needs at least two rows for baseline validation."
            )
        total_rows = int(class_counts.sum())
        if total_rows:
            minority_share = float(class_counts.min()) / total_rows
            if minority_share < 0.05:
                report.warning(
                    f"{name}: minority class is only {minority_share:.1%} of training "
                    "rows; consider stratified evaluation and unbalanced metrics."
                )

    if usage_present:
        valid_usage = {"Public", "Private", "Ignored"}
        unknown_usage = set(solution[usage].dropna().unique()) - valid_usage
        if unknown_usage:
            report.error(f"Unknown Usage values: {sorted(unknown_usage)}")
        if solution[usage].isna().any():
            report.error("Solution Usage contains missing values.")
        for split in ("Public", "Private"):
            subset = solution[solution[usage] == split]
            if subset.empty:
                report.error(f"No {split} rows in solution.")
            elif is_mcc(config) and subset[target].nunique() != 2:
                report.error(f"{split} solution needs both classes for stable MCC checks.")
        for split in ("Public", "Private"):
            share = float(solution[usage].eq(split).mean())
            if 0 < share < 0.1:
                report.warning(
                    f"Solution {split} split is only {share:.1%} of rows; MCC may be unstable."
                )

    for (name, frame), columns in zip(train_frames, train_feature_lists):
        if frame[columns].isna().any().any():
            report.warning(
                f"{name}: features contain missing values; the default baseline imputes them."
            )
    for (name, frame), columns in zip(test_frames, test_feature_lists):
        if frame[columns].isna().any().any():
            report.warning(
                f"{name}: features contain missing values; the default baseline imputes them."
            )

    train_ids = [value for _, frame in train_frames for value in frame[id_column].tolist()]
    overlap = set(train_ids) & set(test_ids)
    if overlap:
        report.warning(
            f"Train and test IDs overlap in {len(overlap)} row(s); check for ID leakage."
        )
    id_dtypes = {name: str(frame[id_column].dtype) for name, frame in named_frames}
    if len(set(id_dtypes.values())) > 1:
        report.warning(f"ID column dtypes differ across files: {id_dtypes}.")
    mismatch_features = [
        column
        for column in base_train_features
        if train_frames[0][1][column].dtype != test_frames[0][1][column].dtype
    ]
    if mismatch_features:
        report.warning(
            f"Train/test feature dtypes differ for columns: {mismatch_features}."
        )

    public_records = [file_record(public_dir, relative) for relative in public_files]
    solution_record = file_record(private_dir, solution_rel)
    fingerprint_payload = {
        "competition_slug": slug,
        "data_config": data,
        "public_files": public_records,
        "solution": solution_record,
    }
    fingerprint = stable_hash(fingerprint_payload)
    manifest = {
        "schema_version": 1,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "competition_slug": slug,
        "data_fingerprint": fingerprint,
        "solution_usage_mode": "explicit" if usage_present else "auto_sampled",
        "public_files": public_records,
        "private_solution": solution_record,
        "tables": {
            "train": {
                "files": len(train_frames),
                "rows": sum(len(frame) for _, frame in train_frames),
                "columns": len(train_frames[0][1].columns),
            },
            "test": {
                "files": len(test_frames),
                "rows": sum(len(frame) for _, frame in test_frames),
                "columns": len(test_frames[0][1].columns),
            },
            "sample_submission": {"rows": len(sample), "columns": len(sample.columns)},
            "solution": {"rows": len(solution), "columns": len(solution.columns)},
        },
    }

    if not report.errors:
        aligned = solution.set_index(id_column).loc[test_ids]
        output = pd.DataFrame({id_column: test_ids, target: aligned[target].to_numpy()})
        submissions = {
            "perfect_submission.csv": output,
            "zero_submission.csv": pd.DataFrame(
                {id_column: test_ids, target: np.zeros(len(test_ids), dtype=int)}
            ),
            "random_submission.csv": pd.DataFrame({
                id_column: test_ids,
                target: np.random.default_rng(
                    int(config["baseline"].get("random_state", 42))
                ).integers(0, 2, size=len(test_ids)),
            }),
        }
        for filename, frame in submissions.items():
            frame.to_csv(private_dir / filename, index=False)
        report.note("Generated perfect, zero and deterministic random submissions in data/private/.")

    if write_manifest and not report.errors:
        write_json(project / "reports/data-manifest.json", manifest)
        report.note("Wrote reports/data-manifest.json.")

    report.note(f"Public files declared: {len(public_files)}.")
    report.note(
        f"Train files: {len(train_frames)}; test files: {len(test_frames)}; "
        f"test rows: {len(test_ids)}."
    )
    if usage_present:
        for split in ("Public", "Private", "Ignored"):
            count = int(solution[usage].eq(split).sum())
            report.note(f"Solution Usage={split}: {count} rows.")
    else:
        report.note(
            "Solution has no Usage column; Kaggle will auto-sample Public/Private rows."
        )
    report.note(f"Data fingerprint: {fingerprint}")
    return report, manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, required=True)
    args = parser.parse_args()
    report, _ = validate_project(args.project)
    report.print()
    sys.exit(1 if report.errors else 0)


if __name__ == "__main__":
    main()
