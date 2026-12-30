#!/usr/bin/env python3
"""Run a reviewed project prepare_data.py and persist provenance metadata."""

from __future__ import annotations

import argparse
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from _common import load_config, sha256_file, write_json


def directory_summary(path: Path) -> dict[str, Any]:
    if not path.is_dir():
        return {"exists": False, "files": 0, "bytes": 0}
    files = [item for item in path.rglob("*") if item.is_file()]
    return {
        "exists": True,
        "files": len(files),
        "bytes": sum(item.stat().st_size for item in files),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, required=True)
    parser.add_argument(
        "--confirm-reviewed",
        action="store_true",
        help="Confirm that prepare_data.py was manually reviewed before execution.",
    )
    parser.add_argument(
        "--source-note",
        required=True,
        help="Provenance note for prepare_data.py (source, author, version or link).",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=300,
        help="Execution timeout in seconds (default: 300).",
    )
    args = parser.parse_args()

    project = args.project.resolve()
    load_config(project)
    script = project / "prepare_data.py"
    if not script.is_file():
        raise FileNotFoundError(f"Missing script: {script}")
    if script.is_symlink():
        raise ValueError("prepare_data.py must not be a symlink.")
    note = args.source_note.strip()
    if not note:
        raise ValueError("--source-note cannot be empty.")
    if args.timeout <= 0:
        raise ValueError("--timeout must be positive.")
    if not args.confirm_reviewed:
        raise ValueError(
            "Refusing to run prepare_data.py without --confirm-reviewed. "
            "Review the checklist in references/prepare-data-review.md first."
        )

    started = datetime.now(timezone.utc)
    timed_out = False
    return_code = 1
    stdout = ""
    stderr = ""
    try:
        result = subprocess.run(
            [sys.executable, str(script)],
            cwd=project,
            text=True,
            capture_output=True,
            check=False,
            timeout=args.timeout,
        )
        stdout = result.stdout
        stderr = result.stderr
        return_code = result.returncode
    except subprocess.TimeoutExpired as exc:
        timed_out = True
        stdout = exc.stdout.decode() if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        stderr = exc.stderr.decode() if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        return_code = 124
        stderr += f"\nprepare_data.py timed out after {args.timeout} seconds."
    completed = datetime.now(timezone.utc)
    if stdout:
        print(stdout, end="")
    if stderr:
        print(stderr, end="", file=sys.stderr)

    report = {
        "source_note": note,
        "script": "prepare_data.py",
        "script_sha256": sha256_file(script),
        "started_at": started.isoformat(),
        "completed_at": completed.isoformat(),
        "timeout_seconds": args.timeout,
        "timed_out": timed_out,
        "return_code": return_code,
        "input_dir": directory_summary(project / "data/source"),
        "public_dir": directory_summary(project / "data/public"),
        "private_dir": directory_summary(project / "data/private"),
        "stdout_tail": stdout[-4000:],
        "stderr_tail": stderr[-4000:],
    }
    write_json(project / "reports/prepare-data-run.json", report)
    if timed_out:
        raise RuntimeError(
            "prepare_data.py timed out; see reports/prepare-data-run.json."
        )
    if return_code != 0:
        raise RuntimeError(
            f"prepare_data.py exited with status {return_code}; see reports/prepare-data-run.json."
        )
    print("prepare_data.py completed; wrote reports/prepare-data-run.json.")


if __name__ == "__main__":
    try:
        main()
    except (
        ValueError,
        KeyError,
        FileNotFoundError,
        RuntimeError,
        OSError,
        subprocess.SubprocessError,
    ) as exc:
        print(f"prepare_data run failed: {exc}", file=sys.stderr)
        sys.exit(1)
