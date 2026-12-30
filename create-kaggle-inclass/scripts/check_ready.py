#!/usr/bin/env python3
"""Check local, draft or launch readiness without changing remote state."""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

from _common import (
    MIN_KAGGLE_CLI_VERSION,
    Report,
    as_path_list,
    installed_kaggle_version,
    is_mcc,
    load_config,
    normalize_bool_like,
    normalize_dataset_license,
    normalize_int_like,
    normalize_number_like,
    normalize_who_can_join,
    safe_relative,
    sha256_file,
    version_tuple,
)
from _pages import resolve_metadata_pages
from check_remote import perform_readback
from validate_data import validate_project

PLACEHOLDERS = ("{{", "TODO", "请填写", "请在此", "请主持人")
PRIVATE_BASELINE_MARKERS = (
    "data/private",
    "solution.csv",
    "perfect_submission.csv",
    "zero_submission.csv",
    "random_submission.csv",
    "generation_metadata.json",
    "verification.json",
    "KAGGLE_KEY",
    "KAGGLE_API_TOKEN",
    "credentials.json",
)
STAGED_PUSH_FILES = ("baseline.ipynb", "kernel-metadata.json")


def kernel_is_private(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered == "true":
            return True
        if lowered == "false":
            return False
    return None


def check_environment(report: Report, strict: bool) -> None:
    version = installed_kaggle_version()
    required = ".".join(str(part) for part in MIN_KAGGLE_CLI_VERSION)
    if version is None:
        message = (
            "Kaggle CLI is not installed in the current environment; "
            "run `uv sync` in the project directory."
        )
        if strict:
            report.error(message)
        else:
            report.warning(message)
        return
    if version_tuple(version) < MIN_KAGGLE_CLI_VERSION:
        report.error(
            f"Kaggle CLI {version} is too old; require >= {required}. Run `uv sync`."
        )
    else:
        report.note(f"Kaggle CLI version: {version}")


def load_json(path: Path, report: Report) -> dict[str, Any]:
    if not path.is_file():
        report.error(f"Missing report: {path}")
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        report.error(f"Cannot parse {path}: {exc}")
        return {}
    if not isinstance(payload, dict):
        report.error(f"Report must contain an object: {path}")
        return {}
    return payload


def require_flags(
    verification: dict[str, Any], names: list[str], report: Report
) -> None:
    for name in names:
        if verification.get(name) is not True:
            report.error(f"Verification is not confirmed: {name}")


def check_local(project: Path, config: dict[str, Any], report: Report) -> None:
    # validate_project always regenerates the private Sandbox submissions, so the
    # gate never has to prove that stale Sandbox files were refreshed.
    validation, current = validate_project(project, write_manifest=False)
    report.extend(validation)
    if current is None:
        return
    saved = load_json(project / "reports/data-manifest.json", report)
    if saved.get("data_fingerprint") != current["data_fingerprint"]:
        report.error("Data manifest is missing or stale; rerun validate_data.py.")
        return
    fingerprint = current["data_fingerprint"]
    baseline = config["baseline"]
    if not baseline.get("enabled", True):
        report.note("Baseline disabled; skipping baseline artifact checks.")
        return

    baseline_manifest = load_json(project / "reports/baseline-manifest.json", report)
    if baseline_manifest.get("data_fingerprint") != fingerprint:
        report.error("Baseline is not bound to the current data fingerprint; rerun prepare_baseline.py.")
    baseline_dir = project / "notebooks/baseline"
    for name in ("baseline.ipynb", "kernel-metadata.json"):
        if not (baseline_dir / name).is_file():
            report.error(f"Missing baseline artifact: {baseline_dir / name}")
    visibility = str(baseline.get("visibility", "public")).lower()
    if visibility not in {"public", "private"}:
        report.error("baseline.visibility must be public or private.")
    if baseline_manifest.get("visibility") not in (None, visibility):
        report.error("baseline.visibility changed; rerun prepare_baseline.py.")
    metadata_path = baseline_dir / "kernel-metadata.json"
    if metadata_path.is_file():
        kernel_metadata = load_json(metadata_path, report)
        is_private = kernel_is_private(kernel_metadata.get("is_private"))
        if is_private is None:
            report.error("kernel-metadata.json has invalid is_private value.")
        elif visibility in {"public", "private"} and is_private != (
            visibility == "private"
        ):
            report.error(
                "kernel-metadata.json is_private does not match baseline.visibility; "
                "rerun prepare_baseline.py."
            )
    push_dir = baseline_dir / "push"
    if not push_dir.is_dir():
        report.error("Missing baseline push staging directory; rerun prepare_baseline.py.")
    else:
        push_files = sorted(
            path.relative_to(push_dir).as_posix()
            for path in push_dir.rglob("*")
            if path.is_file()
        )
        if push_files != sorted(STAGED_PUSH_FILES):
            report.error(
                f"Baseline staging directory must contain exactly {list(STAGED_PUSH_FILES)}; "
                f"found {push_files}. Rerun prepare_baseline.py."
            )
    if visibility == "public":
        scan_paths = [
            path
            for path in (
                baseline_dir / "baseline.py",
                baseline_dir / "baseline.ipynb",
                *(push_dir.rglob("*") if push_dir.is_dir() else []),
            )
            if path.is_file()
        ]
        for path in scan_paths:
            try:
                text = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                report.error(f"Public baseline contains non-text file: {path}")
                continue
            for marker in PRIVATE_BASELINE_MARKERS:
                if marker in text:
                    report.error(
                        f"Public baseline {path.name} references private marker {marker!r}."
                    )
    if baseline.get("mode") == "generated":
        run = load_json(project / "reports/baseline-run.json", report)
        if run.get("data_fingerprint") != fingerprint:
            report.error("Local baseline run is missing or stale; rerun the generated baseline.py.")
        output = baseline_dir / "output/submission.csv"
        if not output.is_file():
            report.error(f"Missing local baseline output: {output}")
        elif run.get("submission_sha256") != sha256_file(output):
            report.error("Local baseline output hash does not match baseline-run.json.")
    report.note("Local data and baseline artifact checks completed.")


def check_draft(project: Path, config: dict[str, Any], report: Report) -> None:
    competition = config["competition"]
    for key in ("title", "slug", "brief_description", "deadline", "kaggle_username"):
        raw_value = competition.get(key)
        value = "" if raw_value is None else str(raw_value).strip()
        if (
            not value
            or value.lower() == "none"
            or any(marker in value for marker in PLACEHOLDERS)
        ):
            report.error(f"Competition setting needs a finalized value: {key}")
    try:
        pages = resolve_metadata_pages(project)
    except (ValueError, FileNotFoundError) as exc:
        report.error(str(exc))
        pages = []
    manifest_path = project / "host/pages-manifest.json"
    manifest = load_json(manifest_path, report) if manifest_path.is_file() else {}
    manifest_pages = manifest.get("pages") if isinstance(manifest, dict) else None
    if manifest_pages != pages:
        report.error(
            "host/pages-manifest.json is missing or stale; run sync_project.py."
        )
    for page in pages:
        path = project / page["source"]
        text = path.read_text(encoding="utf-8")
        if any(marker in text for marker in PLACEHOLDERS):
            report.error(f"Metadata page still contains drafting placeholders: {path}")
        host_path = project / page["host_file"]
        if not host_path.is_file() or host_path.read_text(encoding="utf-8") != text:
            report.error(f"Host page is not synchronized with metadata: {host_path}")
    declared = [
        *as_path_list(config["data"]["train"], "data.train"),
        *as_path_list(config["data"]["test"], "data.test"),
        str(config["data"]["sample_submission"]),
        str(config["data"]["id_column"]),
        str(config["data"]["target_column"]),
    ]
    docs = [project / "metadata/data.md", project / "data/public/data_dictionary.md"]
    for doc in docs:
        if not doc.is_file():
            continue
        text = doc.read_text(encoding="utf-8")
        unmentioned = [item for item in declared if item not in text]
        if unmentioned:
            report.error(
                f"{doc} does not mention {unmentioned}; update it to match competition.yaml."
            )
    for item in config["data"].get("public_files", []):
        try:
            relative = safe_relative(item)
        except ValueError as exc:
            report.error(f"Invalid public file path: {exc}")
            continue
        public_path = project / "data/public" / Path(*relative.parts)
        if not public_path.is_file() or public_path.suffix.lower() not in {".md", ".txt"}:
            continue
        try:
            text = public_path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        if any(marker in text for marker in PLACEHOLDERS):
            report.warning(
                f"Public text file still contains drafting placeholders: {public_path}"
            )
    host_metadata = load_json(project / "host/competition-metadata.json", report)
    expected_metadata = {
        "title": competition["title"],
        "slug": competition["slug"],
        "briefDescription": competition["brief_description"],
        "privacy": competition["privacy"],
        "disableKernels": not bool(competition.get("notebooks_enabled", True)),
    }
    for key, expected in expected_metadata.items():
        if host_metadata.get(key) != expected:
            report.error(f"Host competition metadata is stale for {key}; synchronize it with competition.yaml.")
    host_settings = load_json(project / "host/settings.json", report)
    # Only fields the CLI can actually update belong here; the boolean settings
    # must be confirmed on the web (see references/web-checklist.md).
    expected_settings = {
        "briefDescription": competition["brief_description"],
        "deadline": competition["deadline"],
    }
    for key, expected in expected_settings.items():
        if host_settings.get(key) != expected:
            report.error(f"Host settings are stale for {key}; synchronize them with competition.yaml.")


def report_readback(readback: dict[str, Any] | None, report: Report) -> None:
    """Surface the fresh in-process readback; its own checks already ran."""
    if readback is None:
        return
    for warning in readback.get("warnings") or []:
        report.warning(f"Remote readback: {warning}")
    for error in readback.get("errors") or []:
        report.error(f"Remote readback: {error}")


def check_launch(
    project: Path,
    config: dict[str, Any],
    report: Report,
    readback: dict[str, Any] | None,
) -> None:
    verification = load_json(project / "reports/verification.json", report)
    if not verification:
        return
    manual = verification.get("manual_web_confirmed")
    if not isinstance(manual, dict):
        report.error(
            "verification.json is missing the manual_web_confirmed section; "
            "recreate it from assets/verification.json."
        )
        return
    required_flags = [
        "remote_competition_created",
        "settings_readback_verified",
        "pages_readback_verified",
        "public_data_uploaded",
        "metric_configured",
        "solution_ready",
        "deadline_verified",
        "pages_published",
        "launch_checklist_passed",
    ]
    require_flags(manual, required_flags, report)

    metric = config["competition"]["metric"]
    perfect = normalize_number_like(manual.get("perfect_sandbox_score"))
    if perfect is None:
        report.error(
            "Perfect Sandbox score is missing or cannot be parsed: "
            f"{manual.get('perfect_sandbox_score')!r}."
        )
    elif not math.isclose(perfect, float(metric["perfect_score"]), abs_tol=1e-8):
        report.error("Perfect Sandbox score does not match the configured expectation.")
    random_score = normalize_number_like(manual.get("random_sandbox_score"))
    if random_score is None:
        report.error(
            "Random Sandbox score is missing or cannot be parsed: "
            f"{manual.get('random_sandbox_score')!r}."
        )
    if is_mcc(config):
        zero = normalize_number_like(manual.get("zero_sandbox_score"))
        if zero is None:
            report.error(
                "Zero Sandbox score is missing or cannot be parsed: "
                f"{manual.get('zero_sandbox_score')!r}."
            )
        elif not math.isclose(zero, float(metric["zero_score"]), abs_tol=1e-8):
            report.error("Zero Sandbox score does not match the MCC expectation.")

    competition = config["competition"]
    expected_web = {
        "notebooks_enabled": normalize_bool_like(
            competition.get("notebooks_enabled", True)
        ),
        "rules_required": normalize_bool_like(competition.get("rules_required", True)),
        "code_competition": normalize_bool_like(
            competition.get("code_competition", False)
        ),
        "submissions_enabled": normalize_bool_like(
            competition.get("submissions_enabled", True)
        ),
        "daily_submissions": normalize_int_like(competition["daily_submissions"]),
        "final_submissions": normalize_int_like(competition["final_submissions"]),
        "max_team_size": normalize_int_like(competition["max_team_size"]),
        "who_can_join": normalize_who_can_join(competition["who_can_join"]),
        "dataset_license": normalize_dataset_license(competition["dataset_license"]),
    }
    actual_web = manual.get("web_settings")
    if not isinstance(actual_web, dict):
        report.error("verification.manual_web_confirmed.web_settings is missing.")
    else:
        for key, expected in expected_web.items():
            actual = actual_web.get(key)
            if key == "who_can_join":
                normalized = normalize_who_can_join(actual)
            elif key == "dataset_license":
                normalized = normalize_dataset_license(actual)
            elif key in {
                "notebooks_enabled",
                "rules_required",
                "code_competition",
                "submissions_enabled",
            }:
                normalized = normalize_bool_like(actual)
            else:
                normalized = normalize_int_like(actual)
            if normalized != expected:
                report.error(
                    f"Manual web setting {key!r} does not match competition.yaml: "
                    f"expected {expected!r}, got {actual!r}."
                )

    post_launch = verification.get("post_launch_checks")
    if config["baseline"].get("enabled", True):
        post_launch = post_launch if isinstance(post_launch, dict) else {}
        for flag, pending in (
            ("notebook_kernel_complete", "baseline notebook has not been run on Kaggle"),
            ("notebook_output_valid", "cloud baseline output has not been validated"),
            ("baseline_visible_to_participants", "baseline is not visible to participants"),
        ):
            if post_launch.get(flag) is not True:
                report.warning(f"Post-launch check pending: {pending}.")

    report_readback(readback, report)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, required=True)
    parser.add_argument("--stage", choices=("local", "draft", "launch"), default="local")
    args = parser.parse_args()
    project = args.project.resolve()
    report = Report()
    try:
        config = load_config(project)
    except (ValueError, KeyError, TypeError, FileNotFoundError) as exc:
        report.error(str(exc))
        report.print()
        sys.exit(1)

    check_environment(report, strict=args.stage != "local")
    readback: dict[str, Any] | None = None
    try:
        check_local(project, config, report)
        if args.stage in ("draft", "launch"):
            check_draft(project, config, report)
        if args.stage == "launch":
            try:
                readback = perform_readback(project, config, "launch")
            except Exception as exc:  # defensive CLI failure path
                report.error(f"Cannot refresh remote readback: {exc}")
            check_launch(project, config, report, readback)
    except Exception as exc:  # always print what was collected before exiting
        report.error(f"Readiness check aborted: {exc}")
    report.note(f"Readiness stage checked: {args.stage}.")
    report.print()
    sys.exit(1 if report.errors else 0)


if __name__ == "__main__":
    main()
