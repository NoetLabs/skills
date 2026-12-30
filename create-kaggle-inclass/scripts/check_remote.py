#!/usr/bin/env python3
"""Read-only remote competition verification saved to reports/remote-readback.json."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from _common import (
    expected_api_settings,
    extract_api_settings,
    load_config,
    write_json,
)
from _pages import resolve_metadata_pages


def kaggle_executable() -> str:
    executable = shutil.which("kaggle")
    if not executable:
        raise FileNotFoundError(
            "Kaggle CLI is not available on PATH; run `uv sync` and use `uv run`."
        )
    return executable


def parse_json_with_token(output: str) -> tuple[Any, str | None]:
    lines: list[str] = []
    token: str | None = None
    for line in output.splitlines():
        if line.startswith("Next Page Token ="):
            token = line.split("=", 1)[1].strip()
        else:
            lines.append(line)
    text = "\n".join(lines).strip()
    if not text or text in {"No pages found", "No files found"}:
        return [], token
    try:
        return json.loads(text), token
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Cannot parse CLI JSON output: {exc}\n{text}") from exc


def run_json(
    project: Path,
    kaggle: str,
    args: list[str],
    allow_plain_empty: bool = False,
) -> Any:
    result = subprocess.run(
        [kaggle, *args],
        cwd=project,
        text=True,
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"Command failed ({result.returncode}): kaggle {' '.join(args)}\n"
            f"{result.stdout}{result.stderr}"
        )
    output = result.stdout.strip()
    if not output or (
        allow_plain_empty and output in {"No pages found", "No files found"}
    ):
        return []
    payload, _ = parse_json_with_token(output)
    return payload


def extract_names(payload: Any, keys: tuple[str, ...]) -> list[str]:
    if isinstance(payload, dict):
        payload = payload.get("pages", payload.get("files", payload.get("items", [])))
    if not isinstance(payload, list):
        return []
    names: list[str] = []
    for item in payload:
        if isinstance(item, str):
            names.append(item)
        elif isinstance(item, dict):
            for key in keys:
                value = item.get(key)
                if value is not None:
                    names.append(str(value))
                    break
    return sorted(set(names))


def list_remote_files(project: Path, kaggle: str, slug: str) -> list[str]:
    """List all public file names, handling Next Page Token output and paging."""
    page_token: str | None = None
    names: list[str] = []
    seen_tokens: set[str] = set()
    while True:
        args = [
            "competitions",
            "files",
            slug,
            "--page-size",
            "200",
            "--format",
            "json",
        ]
        if page_token:
            args.extend(["--page-token", page_token])
        result = subprocess.run(
            [kaggle, *args],
            cwd=project,
            text=True,
            capture_output=True,
            check=False,
        )
        if result.returncode != 0:
            raise RuntimeError(
                f"Command failed ({result.returncode}): kaggle {' '.join(args)}\n"
                f"{result.stdout}{result.stderr}"
            )
        payload, next_token = parse_json_with_token(result.stdout.strip())
        names.extend(extract_names(payload, ("name", "fileName")))
        if not next_token:
            break
        if next_token in seen_tokens:
            raise RuntimeError(f"Repeated next page token from files: {next_token}")
        seen_tokens.add(next_token)
        page_token = next_token
    return sorted(set(names))


def local_page_names(project: Path) -> list[str]:
    manifest_path = project / "host/pages-manifest.json"
    if manifest_path.is_file():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            pages = manifest.get("pages", [])
            names = [
                str(page["page_name"])
                for page in pages
                if isinstance(page, dict) and "page_name" in page
            ]
            if names:
                return sorted(set(names))
        except (OSError, json.JSONDecodeError, TypeError, KeyError):
            pass
    try:
        return sorted(page["page_name"] for page in resolve_metadata_pages(project))
    except (ValueError, FileNotFoundError, KeyError):
        return []


def perform_readback(
    project: Path,
    config: dict[str, Any],
    stage: str,
    kaggle: str | None = None,
    write_report: bool = True,
) -> dict[str, Any]:
    project = project.resolve()
    slug = str(config["competition"]["slug"])
    kaggle = kaggle or kaggle_executable()
    errors: list[str] = []
    warnings: list[str] = []

    try:
        raw_settings = run_json(
            project,
            kaggle,
            ["competitions", "settings", "get", slug, "--json"],
        )
        if not isinstance(raw_settings, dict):
            raise RuntimeError("Settings get did not return a JSON object.")
        api_settings, unknown_fields = extract_api_settings(raw_settings)
    except RuntimeError as exc:
        api_settings, unknown_fields = {}, []
        errors.append(str(exc))

    if unknown_fields:
        warnings.append(
            "Settings fields not reported by the API; confirm them on the web: "
            f"{unknown_fields}."
        )
    expected_api = expected_api_settings(config)
    if api_settings:
        for key, expected in expected_api.items():
            if key in unknown_fields:
                continue
            if api_settings.get(key) != expected:
                errors.append(
                    f"Remote setting {key!r} expected {expected!r}, "
                    f"got {api_settings.get(key)!r}."
                )

    try:
        pages_payload = run_json(
            project,
            kaggle,
            ["competitions", "pages", "list", slug, "--format", "json"],
            allow_plain_empty=True,
        )
        remote_pages = extract_names(pages_payload, ("name", "pageName"))
        local_names = local_page_names(project)
        remote_by_lower = {name.lower(): name for name in remote_pages}
        local_lower = {name.lower() for name in local_names}
        missing_pages = [
            name for name in local_names if name.lower() not in remote_by_lower
        ]
        case_mismatch = [
            (name, remote_by_lower[name.lower()])
            for name in local_names
            if name.lower() in remote_by_lower and remote_by_lower[name.lower()] != name
        ]
        extra_pages = [name for name in remote_pages if name.lower() not in local_lower]
        if missing_pages:
            errors.append(f"Remote competition is missing pages: {missing_pages}.")
        if case_mismatch:
            warnings.append(
                "Remote page names differ only in case; not a launch blocker: "
                f"{case_mismatch}."
            )
        if extra_pages:
            warnings.append(
                f"Remote competition has pages not in local manifest: {extra_pages}."
            )
    except RuntimeError as exc:
        remote_pages = []
        errors.append(str(exc))

    try:
        remote_files = list_remote_files(project, kaggle, slug)
        expected_files = sorted(
            str(item) for item in config["data"].get("public_files", [])
        )
        if expected_files != remote_files:
            errors.append(
                "Remote public files do not match competition.yaml: "
                f"expected {expected_files}, got {remote_files}."
            )
    except RuntimeError as exc:
        remote_files = []
        errors.append(str(exc))

    solution: dict[str, Any] | None = None
    if stage == "launch":
        try:
            solution_raw = run_json(
                project,
                kaggle,
                ["competitions", "solution", "status", slug, "--json"],
            )
            if not isinstance(solution_raw, dict):
                raise RuntimeError("Solution status did not return a JSON object.")
            solution = {
                "ready": bool(solution_raw.get("ready")),
                "setup_error": solution_raw.get("setupError")
                or solution_raw.get("setup_error"),
            }
            if not solution["ready"]:
                errors.append("Remote solution is not ready.")
            if solution["setup_error"]:
                errors.append(
                    f"Remote solution setup error: {solution['setup_error']}"
                )
        except RuntimeError as exc:
            errors.append(str(exc))

    report = {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "stage": stage,
        "competition_slug": slug,
        "ok": not errors,
        "errors": errors,
        "warnings": warnings,
        "api_settings": api_settings,
        "api_unknown_fields": unknown_fields,
        "pages": remote_pages,
        "files": remote_files,
        "solution": solution,
    }
    if write_report:
        write_json(project / "reports/remote-readback.json", report)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, required=True)
    parser.add_argument("--stage", choices=("draft", "launch"), default="draft")
    args = parser.parse_args()

    project = args.project.resolve()
    config = load_config(project)
    slug = str(config["competition"]["slug"])
    kaggle = kaggle_executable()
    report = perform_readback(project, config, args.stage, kaggle=kaggle)
    for warning in report.get("warnings", []):
        print(f"[WARN] {warning}")
    if report["errors"]:
        for message in report["errors"]:
            print(f"[ERROR] {message}")
        print(f"Remote readback failed with {len(report['errors'])} error(s).")
        sys.exit(1)
    print(f"Remote readback OK for {slug} ({args.stage}).")


if __name__ == "__main__":
    try:
        main()
    except (
        ValueError,
        KeyError,
        TypeError,
        FileNotFoundError,
        RuntimeError,
        OSError,
        json.JSONDecodeError,
    ) as exc:
        print(f"Remote readback failed: {exc}", file=sys.stderr)
        sys.exit(1)
