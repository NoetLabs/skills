#!/usr/bin/env python3
"""Canonical Kaggle competition page mapping shared by skill scripts."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

PAGE_SPECS: tuple[dict[str, Any], ...] = (
    {
        "page_name": "abstract",
        "metadata_file": "abstract.md",
        "post_title": "竞赛摘要",
        "required": True,
    },
    {
        "page_name": "description",
        "metadata_file": "overview.md",
        "post_title": "竞赛概览",
        "required": True,
    },
    {
        "page_name": "evaluation",
        "metadata_file": "evaluation.md",
        "post_title": "评分方式",
        "required": True,
    },
    {
        "page_name": "data-description",
        "metadata_file": "data.md",
        "post_title": "数据说明",
        "required": True,
    },
    {
        "page_name": "rules",
        "metadata_file": "rules.md",
        "post_title": "竞赛规则",
        "required": True,
    },
)

KNOWN_METADATA_FILES = {spec["metadata_file"]: spec["page_name"] for spec in PAGE_SPECS}
PAGE_NAME_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def page_specs() -> list[dict[str, Any]]:
    return [dict(spec) for spec in PAGE_SPECS]


def resolve_metadata_pages(project: Path) -> list[dict[str, Any]]:
    """Resolve required and optional metadata pages into canonical page records."""
    metadata_dir = project / "metadata"
    if not metadata_dir.is_dir():
        raise FileNotFoundError(f"Missing metadata directory: {metadata_dir}")

    pages: list[dict[str, Any]] = []
    seen: set[str] = set()

    for spec in PAGE_SPECS:
        source = metadata_dir / spec["metadata_file"]
        if not source.is_file():
            raise FileNotFoundError(f"Missing metadata page: {source}")
        page_name = spec["page_name"]
        seen.add(page_name)
        pages.append({
            "page_name": page_name,
            "source": f"metadata/{spec['metadata_file']}",
            "host_file": f"host/pages/{page_name}.md",
            "post_title": spec["post_title"],
            "required": spec["required"],
        })

    known_files = set(KNOWN_METADATA_FILES)
    for source in sorted(metadata_dir.glob("*.md")):
        if source.name in known_files:
            continue
        page_name = source.stem.strip().lower()
        if not PAGE_NAME_PATTERN.fullmatch(page_name):
            raise ValueError(
                f"Optional metadata page name must be lowercase kebab-case: {source.name}"
            )
        if page_name in seen:
            raise ValueError(f"Duplicate page name after mapping: {page_name}")
        seen.add(page_name)
        pages.append({
            "page_name": page_name,
            "source": f"metadata/{source.name}",
            "host_file": f"host/pages/{page_name}.md",
            "post_title": source.stem,
            "required": False,
        })

    return pages
