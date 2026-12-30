#!/usr/bin/env python3
"""Generate or register a baseline notebook bound to the current data fingerprint."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from string import Template

from _common import (
    as_path_list,
    load_config,
    notebook_slug_from_title,
    write_json,
)
from validate_data import validate_project

SKILL_DIR = Path(__file__).resolve().parents[1]


def source_to_cells(source: str) -> list[dict]:
    cells: list[dict] = []
    current_type = "code"
    current_lines: list[str] = []

    def flush() -> None:
        nonlocal current_lines
        text = "\n".join(current_lines).strip("\n")
        if text.strip():
            cell_id = f"cell-{len(cells)}"
            cells.append({
                "cell_type": current_type,
                "id": cell_id,
                "execution_count": None,
                "metadata": {},
                "outputs": [],
                "source": text.splitlines(keepends=True),
            } if current_type == "code" else {
                "cell_type": "markdown",
                "id": cell_id,
                "metadata": {},
                "source": text.splitlines(keepends=True),
            })
        current_lines = []

    for line in source.splitlines():
        if line.startswith("# %%"):
            flush()
            current_type = "markdown" if "[markdown]" in line else "code"
            continue
        if current_type == "markdown":
            if line.startswith("# "):
                line = line[2:]
            elif line.startswith("#"):
                line = line[1:]
        current_lines.append(line)
    flush()
    return cells


def current_fingerprint(project: Path) -> str:
    report, manifest = validate_project(project, write_manifest=False)
    if report.errors or manifest is None:
        raise ValueError("Data validation failed: " + " | ".join(report.errors))
    saved_path = project / "reports/data-manifest.json"
    if not saved_path.is_file():
        raise FileNotFoundError("Run validate_data.py before preparing the baseline.")
    saved = json.loads(saved_path.read_text(encoding="utf-8"))
    if saved.get("data_fingerprint") != manifest["data_fingerprint"]:
        raise ValueError("Saved data manifest is stale; rerun validate_data.py.")
    return str(manifest["data_fingerprint"])


def stage_push_dir(project: Path, baseline_dir: Path) -> Path:
    push_dir = baseline_dir / "push"
    if push_dir.exists():
        shutil.rmtree(push_dir)
    push_dir.mkdir(parents=True)
    for name in ("baseline.ipynb", "kernel-metadata.json"):
        source = baseline_dir / name
        if not source.is_file():
            raise FileNotFoundError(f"Missing baseline artifact before staging: {source}")
        shutil.copyfile(source, push_dir / name)
    return push_dir


def write_baseline_manifest(
    project: Path,
    fingerprint: str,
    kernel_id: str,
    visibility: str,
) -> None:
    write_json(project / "reports/baseline-manifest.json", {
        "prepared_at": datetime.now(timezone.utc).isoformat(),
        "data_fingerprint": fingerprint,
        "kernel_id": kernel_id,
        "visibility": visibility,
        "push_dir": "notebooks/baseline/push",
    })


def prepare_custom(project: Path, fingerprint: str) -> None:
    baseline_dir = project / "notebooks/baseline"
    notebook = baseline_dir / "baseline.ipynb"
    metadata_path = baseline_dir / "kernel-metadata.json"
    if not notebook.is_file() or not metadata_path.is_file():
        raise FileNotFoundError("Custom mode requires baseline.ipynb and kernel-metadata.json.")
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    config = load_config(project)
    slug = config["competition"]["slug"]
    visibility = str(config["baseline"].get("visibility", "public")).lower()
    if visibility not in {"public", "private"}:
        raise ValueError("baseline.visibility must be public or private.")
    if metadata.get("competition_sources") != [slug]:
        raise ValueError("Custom kernel metadata is not bound to the current competition.")
    if metadata.get("code_file") != "baseline.ipynb":
        raise ValueError("Custom kernel metadata code_file must be baseline.ipynb.")
    stage_push_dir(project, baseline_dir)
    write_baseline_manifest(
        project, fingerprint, str(metadata.get("id", "")), visibility
    )
    print(f"Registered custom baseline: {notebook}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, required=True)
    args = parser.parse_args()
    project = args.project.resolve()
    config = load_config(project)
    baseline = config["baseline"]
    if not baseline.get("enabled", True):
        print("Baseline is disabled in competition.yaml.")
        return
    fingerprint = current_fingerprint(project)
    if baseline.get("mode") == "custom":
        prepare_custom(project, fingerprint)
        return
    if baseline.get("mode") != "generated":
        raise ValueError("baseline.mode must be generated or custom.")
    if baseline.get("model") != "logistic_regression":
        raise ValueError("The generated baseline currently supports logistic_regression only.")

    raw_username = config["competition"].get("kaggle_username")
    username = "" if raw_username is None else str(raw_username).strip()
    if (
        not username
        or username.lower() == "none"
        or "/" in username
        or "{{" in username
    ):
        raise ValueError("Set competition.kaggle_username before preparing kernel metadata.")
    notebook_title = str(baseline["notebook_title"])
    notebook_slug = str(baseline["notebook_slug"])
    if notebook_slug_from_title(notebook_title) != notebook_slug:
        raise ValueError("notebook_title must normalize exactly to notebook_slug; use an ASCII title.")
    fraction = float(baseline.get("validation_fraction", 0.2))
    if not 0 < fraction < 1:
        raise ValueError("baseline.validation_fraction must be between 0 and 1.")
    visibility = str(baseline.get("visibility", "public")).lower()
    if visibility not in {"public", "private"}:
        raise ValueError("baseline.visibility must be public or private.")

    data = config["data"]
    if (
        len(as_path_list(data["train"], "data.train")) > 1
        or len(as_path_list(data["test"], "data.test")) > 1
    ):
        raise ValueError(
            "The generated baseline reads one train and one test file; declare "
            "multiple files only with baseline.mode: custom and implement load_data()."
        )
    template = Template(
        (SKILL_DIR / "assets/baseline-template/baseline.py.tpl").read_text(encoding="utf-8")
    )
    source = template.substitute(
        title=config["competition"]["title"],
        competition_slug_json=json.dumps(config["competition"]["slug"]),
        id_column_json=json.dumps(data["id_column"]),
        target_column_json=json.dumps(data["target_column"]),
        train_file_json=json.dumps(data["train"]),
        test_file_json=json.dumps(data["test"]),
        sample_file_json=json.dumps(data["sample_submission"]),
        random_state=int(baseline.get("random_state", 42)),
        validation_fraction=repr(fraction),
        data_fingerprint_json=json.dumps(fingerprint),
    )
    baseline_dir = project / "notebooks/baseline"
    baseline_dir.mkdir(parents=True, exist_ok=True)
    (baseline_dir / "baseline.py").write_text(source, encoding="utf-8")

    notebook = {
        "cells": source_to_cells(source),
        "metadata": {
            "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
            "language_info": {"name": "python", "version": "3"},
        },
        "nbformat": 4,
        "nbformat_minor": 5,
    }
    write_json(baseline_dir / "baseline.ipynb", notebook)
    kernel_id = f"{username}/{notebook_slug}"
    write_json(baseline_dir / "kernel-metadata.json", {
        "id": kernel_id,
        "title": notebook_title,
        "code_file": "baseline.ipynb",
        "language": "python",
        "kernel_type": "notebook",
        "is_private": "true" if visibility == "private" else "false",
        "enable_gpu": "false",
        "enable_tpu": "false",
        "enable_internet": "false",
        "machine_shape": "",
        "dataset_sources": [],
        "competition_sources": [config["competition"]["slug"]],
        "kernel_sources": [],
        "model_sources": [],
    })
    stage_push_dir(project, baseline_dir)
    write_baseline_manifest(project, fingerprint, kernel_id, visibility)
    print(f"Generated baseline.py and baseline.ipynb in {baseline_dir}")
    print(f"Kernel ID: {kernel_id}")
    print(f"Baseline visibility: {visibility}")
    print(f"Bound data fingerprint: {fingerprint}")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, FileNotFoundError, KeyError, OSError) as exc:
        print(f"Baseline preparation failed: {exc}", file=sys.stderr)
        sys.exit(1)
