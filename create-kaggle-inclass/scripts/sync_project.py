#!/usr/bin/env python3
"""Synchronize competition.yaml and metadata pages into Kaggle host inputs."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

from _common import load_config, write_json
from _pages import resolve_metadata_pages


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, required=True)
    args = parser.parse_args()
    project = args.project.resolve()
    config = load_config(project)
    competition = config["competition"]
    host = project / "host"
    pages_dir = host / "pages"
    pages_dir.mkdir(parents=True, exist_ok=True)

    metadata_path = host / "competition-metadata.json"
    if metadata_path.is_file():
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    else:
        metadata = {
            "disableKernels": False,
            "hackathon": False,
            "cloneCompetitionId": None,
            "cloneExcludeCompetitionData": None,
            "clonePageNames": None,
            "licenseId": None,
            "organizationId": None,
            "numPrizes": None,
            "restrictLinkToEmailList": False,
            "reward": None,
        }
    metadata.update({
        "title": competition["title"],
        "slug": competition["slug"],
        "briefDescription": competition["brief_description"],
        "privacy": competition["privacy"],
        "disableKernels": not bool(competition.get("notebooks_enabled", True)),
    })
    write_json(metadata_path, metadata)
    # Only fields the CLI can reliably update; the boolean settings are set on
    # the web (settings update returns 403 for several of them).
    write_json(host / "settings.json", {
        "briefDescription": competition["brief_description"],
        "deadline": competition["deadline"],
    })

    pages = resolve_metadata_pages(project)
    expected_files = {Path(page["host_file"]).name for page in pages}
    manifest_path = host / "pages-manifest.json"
    old_managed_files: set[str] = set()
    if manifest_path.is_file():
        try:
            old_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            for old_page in old_manifest.get("pages", []):
                if isinstance(old_page, dict) and old_page.get("host_file"):
                    old_managed_files.add(Path(str(old_page["host_file"])).name)
        except (OSError, json.JSONDecodeError, TypeError):
            old_managed_files = set()
    for stale_name in sorted(old_managed_files - expected_files):
        stale = pages_dir / stale_name
        if stale.is_file():
            stale.unlink()
    for existing_page in sorted(pages_dir.glob("*.md")):
        if existing_page.name in expected_files:
            continue
        if existing_page.name not in old_managed_files:
            print(
                f"[WARN] Preserving unmanaged page file not in metadata: "
                f"{existing_page}"
            )

    for page in pages:
        source = project / page["source"]
        target = project / page["host_file"]
        shutil.copyfile(source, target)
    write_json(manifest_path, {"pages": pages})
    print(
        f"Synchronized host settings and {len(pages)} Chinese pages in {host} "
        f"({sum(1 for page in pages if page['required'])} required)."
    )


if __name__ == "__main__":
    try:
        main()
    except (
        ValueError,
        KeyError,
        FileNotFoundError,
        OSError,
        json.JSONDecodeError,
    ) as exc:
        print(f"Project synchronization failed: {exc}", file=sys.stderr)
        sys.exit(1)
