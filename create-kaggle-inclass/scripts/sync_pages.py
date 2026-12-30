#!/usr/bin/env python3
"""Create or update Kaggle competition pages using the local page manifest."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from _common import load_config, write_json


def kaggle_executable() -> str:
    executable = shutil.which("kaggle")
    if not executable:
        raise FileNotFoundError(
            "Kaggle CLI is not available on PATH; run `uv sync` and use `uv run`."
        )
    return executable


def run_kaggle(
    project: Path,
    args: list[str],
    kaggle: str,
    dry_run: bool,
) -> subprocess.CompletedProcess[str] | None:
    command = [kaggle, *args]
    if dry_run:
        print("+ " + " ".join(command))
        return None
    result = subprocess.run(
        command,
        cwd=project,
        text=True,
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"Command failed ({result.returncode}): {' '.join(command)}\n"
            f"{result.stdout}{result.stderr}"
        )
    return result


def list_remote_pages(project: Path, competition: str, kaggle: str) -> set[str]:
    result = subprocess.run(
        [kaggle, "competitions", "pages", "list", competition, "--format", "json"],
        cwd=project,
        text=True,
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(
            "Cannot list competition pages: "
            f"{result.stdout}{result.stderr}"
        )
    output = result.stdout.strip()
    if not output or output == "No pages found":
        return set()
    try:
        payload = json.loads(output)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Cannot parse pages list JSON: {exc}\n{output}") from exc
    if isinstance(payload, dict):
        pages = payload.get("pages", [])
    elif isinstance(payload, list):
        pages = payload
    else:
        raise RuntimeError(f"Unexpected pages list payload: {type(payload).__name__}")
    names: set[str] = set()
    for page in pages:
        if not isinstance(page, dict):
            continue
        name = page.get("name") or page.get("pageName")
        if name:
            names.add(str(name))
    return names


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, required=True)
    parser.add_argument("--dry-run", action="store_true")
    publish_group = parser.add_mutually_exclusive_group()
    publish_group.add_argument("--publish", action="store_true")
    publish_group.add_argument("--unpublish", action="store_true")
    args = parser.parse_args()

    project = args.project.resolve()
    config = load_config(project)
    competition = str(config["competition"]["slug"])
    manifest_path = project / "host/pages-manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(
            f"Missing page manifest: {manifest_path}. Run sync_project.py first."
        )
    manifest: dict[str, Any] = json.loads(manifest_path.read_text(encoding="utf-8"))
    pages = manifest.get("pages")
    if not isinstance(pages, list) or not pages:
        raise ValueError("host/pages-manifest.json contains no pages.")

    kaggle = kaggle_executable()
    existing = list_remote_pages(project, competition, kaggle)
    existing_by_lower = {name.lower(): name for name in existing}
    results: list[dict[str, Any]] = []
    had_error = False

    for page in pages:
        page_name = str(page["page_name"])
        host_file = project / str(page["host_file"])
        entry: dict[str, Any] = {
            "page_name": page_name,
            "host_file": page["host_file"],
        }
        try:
            if not host_file.is_file():
                raise FileNotFoundError(f"Missing synchronized page file: {host_file}")
            # Kaggle may keep a default page as "Description"; update it under its
            # remote name instead of trying to create a lowercase duplicate.
            remote_name = existing_by_lower.get(page_name.lower())
            action = "update" if remote_name else "create"
            target_name = remote_name or page_name
            entry["action"] = action
            entry["remote_page_name"] = target_name
            command = [
                "competitions",
                "pages",
                action,
                competition,
                "--page-name",
                target_name,
                "-f",
                str(host_file),
                "--mime-type",
                "text/markdown",
                "--post-title",
                str(page["post_title"]),
            ]
            note: str | None = None
            if remote_name and remote_name != page_name:
                note = (
                    f"Remote page is named {remote_name!r}; updating it instead of "
                    f"creating {page_name!r}."
                )
            if action == "update" and args.publish:
                command.append("--publish")
            elif action == "update" and args.unpublish:
                command.append("--unpublish")
            elif action == "create" and args.publish:
                command.append("--publish")
            elif action == "create" and args.unpublish:
                note = (
                    f"Page {page_name!r} is new and already unpublished; "
                    "ignoring --unpublish for create."
                )
            if note:
                entry["note"] = note
                print(f"[INFO] {note}")

            result = run_kaggle(project, command, kaggle, args.dry_run)
            entry["ok"] = True
            if args.dry_run:
                entry["dry_run"] = True
                label = "would be"
            else:
                label = "is"
            print(f"Page {page_name!r} {label} {action}d.")
            if result is not None and result.stdout.strip():
                print(result.stdout.strip())
                entry["output"] = result.stdout.strip()
            if not args.dry_run:
                existing.add(target_name)
                existing_by_lower[target_name.lower()] = target_name
        except (FileNotFoundError, RuntimeError, OSError) as exc:
            had_error = True
            entry["ok"] = False
            entry["error"] = str(exc)
            print(f"[ERROR] Page {page_name!r} failed: {exc}")
        results.append(entry)

    missing: list[str] = []
    if not args.dry_run:
        try:
            readback = list_remote_pages(project, competition, kaggle)
            readback_lower = {name.lower() for name in readback}
            missing = [
                page["page_name"]
                for page in pages
                if str(page["page_name"]).lower() not in readback_lower
            ]
            if missing:
                had_error = True
                print(f"[ERROR] Pages missing after synchronization: {missing}")
            else:
                print(f"Verified {len(pages)} page(s) on remote competition {competition}.")
        except RuntimeError as exc:
            had_error = True
            print(f"[ERROR] Cannot verify remote pages: {exc}")

    write_json(
        project / "reports/pages-sync.json",
        {
            "checked_at": datetime.now(timezone.utc).isoformat(),
            "competition_slug": competition,
            "dry_run": bool(args.dry_run),
            "ok": not had_error,
            "results": results,
            "missing_after_sync": missing,
        },
    )
    if had_error:
        sys.exit(1)


if __name__ == "__main__":
    try:
        main()
    except (
        ValueError,
        KeyError,
        FileNotFoundError,
        RuntimeError,
        OSError,
        json.JSONDecodeError,
    ) as exc:
        print(f"Page synchronization failed: {exc}", file=sys.stderr)
        sys.exit(1)
