#!/usr/bin/env python3
"""Shared helpers for the project-level Kaggle InClass skill."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import date, datetime, timezone
from importlib import metadata
from pathlib import Path, PurePosixPath
from typing import Any

import pandas as pd
import yaml

MIN_KAGGLE_CLI_VERSION = (2, 2, 6)

# Internal keys for competition.metric.local_check. display_name must match the
# official Kaggle metric selected on the web; see references/design-conventions.md.
KNOWN_LOCAL_CHECKS = (
    "mcc",
    "accuracy",
    "auc",
    "f1",
    "logloss",
    "rmse",
    "mae",
    "none",
)

REQUIRED_CONFIG_KEYS: dict[str, tuple[str, ...]] = {
    "competition": (
        "title",
        "slug",
        "brief_description",
        "kaggle_username",
        "privacy",
        "deadline",
        "metric",
        "notebooks_enabled",
        "code_competition",
        "rules_required",
        "submissions_enabled",
        "daily_submissions",
        "final_submissions",
        "max_team_size",
        "who_can_join",
        "dataset_license",
    ),
    "data": (
        "task_type",
        "id_column",
        "target_column",
        "usage_column",
        "train",
        "test",
        "sample_submission",
        "solution",
        "public_files",
    ),
    "baseline": ("enabled", "mode"),
}


class Report:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []
        self.notes: list[str] = []

    def error(self, message: str) -> None:
        self.errors.append(message)

    def warning(self, message: str) -> None:
        self.warnings.append(message)

    def note(self, message: str) -> None:
        self.notes.append(message)

    def extend(self, other: "Report") -> None:
        self.errors.extend(other.errors)
        self.warnings.extend(other.warnings)
        self.notes.extend(other.notes)

    def print(self) -> None:
        for message in self.notes:
            print(f"[INFO] {message}")
        for message in self.warnings:
            print(f"[WARN] {message}")
        for message in self.errors:
            print(f"[ERROR] {message}")
        print(
            f"\nSummary: {len(self.errors)} error(s), "
            f"{len(self.warnings)} warning(s), {len(self.notes)} info item(s)."
        )


def normalize_yaml_value(value: Any) -> Any:
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.isoformat()
        return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: normalize_yaml_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [normalize_yaml_value(item) for item in value]
    return value


def validate_deadline_value(value: Any) -> str:
    """Validate that a configured deadline is an explicit UTC ISO-8601 timestamp."""
    if value is None:
        raise ValueError("competition.deadline is required.")
    text = str(value).strip()
    if not text:
        raise ValueError("competition.deadline is required.")
    if "请填写" in text:
        return text
    had_z_suffix = text.endswith("Z")
    candidate = text[:-1] if had_z_suffix else text
    try:
        parsed = datetime.fromisoformat(candidate)
    except ValueError as exc:
        raise ValueError(f"Cannot parse competition.deadline {text!r}") from exc
    if parsed.tzinfo is None:
        if not had_z_suffix:
            raise ValueError(
                "competition.deadline must include an explicit UTC timezone "
                "(use a Z suffix or +00:00)."
            )
    elif parsed.utcoffset().total_seconds() != 0:
        raise ValueError(
            "competition.deadline must use UTC (use a Z suffix or +00:00)."
        )
    parse_deadline(text)
    return text


def load_config(project: Path) -> dict[str, Any]:
    path = project / "competition.yaml"
    if not path.is_file():
        raise FileNotFoundError(f"Missing configuration: {path}")
    config = normalize_yaml_value(yaml.safe_load(path.read_text(encoding="utf-8")))
    if not isinstance(config, dict):
        raise ValueError("competition.yaml must contain a mapping.")
    for key in ("competition", "data", "baseline"):
        if not isinstance(config.get(key), dict):
            raise ValueError(f"competition.yaml is missing the {key} mapping.")
    missing = [
        f"{section}.{key}"
        for section, keys in REQUIRED_CONFIG_KEYS.items()
        for key in keys
        if key not in config[section]
    ]
    if missing:
        raise ValueError(
            "competition.yaml is missing required keys: " + ", ".join(missing)
        )
    metric = config["competition"]["metric"]
    if not isinstance(metric, dict) or not {"local_check", "perfect_score"} <= set(metric):
        raise ValueError(
            "competition.metric must be a mapping with local_check and perfect_score."
        )
    local_check = str(metric.get("local_check", "")).strip().lower()
    if local_check not in KNOWN_LOCAL_CHECKS:
        raise ValueError(
            "competition.metric.local_check must be one of: "
            + ", ".join(KNOWN_LOCAL_CHECKS)
        )
    if local_check == "mcc" and "zero_score" not in metric:
        raise ValueError("competition.yaml is missing competition.metric.zero_score.")
    for field in ("train", "test"):
        as_path_list(config["data"][field], f"data.{field}")
    validate_deadline_value(config["competition"]["deadline"])
    return config


def safe_relative(value: str) -> PurePosixPath:
    text = str(value)
    path = PurePosixPath(text)
    if not text or text.startswith(("/", "\\")) or "\\" in text:
        raise ValueError(f"Path must be a non-empty POSIX relative path: {value!r}")
    if path.is_absolute() or any(part in ("", ".", "..") for part in path.parts):
        raise ValueError(f"Unsafe relative path: {value!r}")
    return path


def as_path_list(value: Any, field: str) -> list[str]:
    """Accept a single path or a non-empty list of paths for a role field."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, list) and value and all(isinstance(item, str) for item in value):
        return list(value)
    raise ValueError(f"{field} must be a path or a non-empty list of paths.")


def read_table(path: Path) -> pd.DataFrame:
    suffix = path.suffix.lower()
    if suffix == ".csv":
        return pd.read_csv(path)
    if suffix in (".parquet", ".pq"):
        return pd.read_parquet(path)
    raise ValueError(f"Unsupported tabular format for {path}; use CSV or Parquet.")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def file_record(base: Path, relative: PurePosixPath) -> dict[str, Any]:
    path = base / Path(*relative.parts)
    return {
        "path": relative.as_posix(),
        "bytes": path.stat().st_size,
        "sha256": sha256_file(path),
    }


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, default=str) + "\n",
        encoding="utf-8",
    )


def stable_hash(payload: Any) -> str:
    serialized = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    ).encode("utf-8")
    return hashlib.sha256(serialized).hexdigest()


def notebook_slug_from_title(title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return re.sub(r"-+", "-", slug)


def is_mcc(config: dict[str, Any]) -> bool:
    return str(config["competition"]["metric"].get("local_check", "")).lower() == "mcc"


def installed_kaggle_version() -> str | None:
    try:
        return metadata.version("kaggle")
    except metadata.PackageNotFoundError:
        return None


def version_tuple(value: str) -> tuple[int, ...]:
    match = re.match(r"(\d+)\.(\d+)\.(\d+)", value.strip())
    if not match:
        return ()
    return tuple(int(part) for part in match.groups())


def normalize_bool_like(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)) and value in (0, 1):
        return bool(value)
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered == "true":
            return True
        if lowered == "false":
            return False
    return None


def normalize_int_like(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if value.is_integer():
            return int(value)
        return None
    if isinstance(value, str):
        text = value.strip()
        if re.fullmatch(r"[+-]?\d+", text):
            return int(text)
        try:
            number = float(text)
        except ValueError:
            return None
        if number.is_integer():
            return int(number)
    return None


def normalize_number_like(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.strip())
        except ValueError:
            return None
    return None


def normalize_who_can_join(value: Any) -> str | None:
    if value is None:
        return None
    lowered = str(value).strip().lower()
    if lowered in {"link", "only people with a link", "only people with link"}:
        return "link"
    if lowered in {"anyone", "public", "everyone"}:
        return "anyone"
    if lowered in {
        "email_list",
        "email list",
        "restricted email list",
        "restricted email list (domain allowlist)",
    }:
        return "email_list"
    return lowered.replace(" ", "_")


def normalize_dataset_license(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip().lower()
    if not text:
        return None
    if text.startswith("cc0") or "public domain" in text:
        return "cc0"
    primary = text.split(":", 1)[0].strip()
    return primary.replace(" ", "-")


def parse_deadline(value: Any) -> datetime:
    if isinstance(value, datetime):
        parsed = value
    else:
        text = str(value).strip()
        if not text:
            raise ValueError("Empty deadline value.")
        had_z_suffix = text.endswith("Z")
        candidate = text[:-1] if had_z_suffix else text
        try:
            parsed = datetime.fromisoformat(candidate)
        except ValueError as exc:
            raise ValueError(f"Cannot parse deadline {value!r}") from exc
        if parsed.tzinfo is None:
            if had_z_suffix:
                parsed = parsed.replace(tzinfo=timezone.utc)
            else:
                raise ValueError(
                    f"Deadline {value!r} has no timezone; use UTC with Z or +00:00."
                )
    if parsed.tzinfo is None:
        raise ValueError(f"Deadline {value!r} has no timezone; use UTC with Z or +00:00.")
    return parsed.astimezone(timezone.utc)


def normalize_deadline(value: Any) -> str | None:
    if value is None:
        return None
    try:
        parsed = parse_deadline(value)
    except ValueError:
        return None
    return parsed.isoformat(timespec="seconds").replace("+00:00", "Z")


def expected_api_settings(config: dict[str, Any]) -> dict[str, Any]:
    competition = config["competition"]
    return {
        "title": str(competition.get("title", "")),
        "brief_description": str(competition.get("brief_description", "")),
        "deadline": normalize_deadline(competition.get("deadline")),
        "notebooks_enabled": bool(competition.get("notebooks_enabled", True)),
        "rules_required": bool(competition.get("rules_required", True)),
        "code_competition": bool(competition.get("code_competition", False)),
        "submissions_enabled": bool(competition.get("submissions_enabled", True)),
    }


def extract_api_settings(raw: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Return normalized settings plus the boolean fields the API did not report.

    Kaggle CLI serializes CompetitionSettings with ignore_defaults=True, so
    fields equal to their proto default are omitted. For booleans the omitted
    value does not reliably match the web UI, so an omitted boolean is returned
    as unknown (None) and listed for manual confirmation instead of being
    compared against a guessed default. Text and date fields stay comparable:
    an omitted title or deadline means the remote value is unset.
    """
    values: dict[str, Any] = {}
    unknown: list[str] = []

    def take(
        key: str,
        candidates: tuple[str, ...],
        transform: Any = None,
        boolean: bool = False,
    ) -> None:
        raw_name = next((name for name in candidates if name in raw), None)
        if raw_name is None or raw.get(raw_name) is None:
            values[key] = None
            if boolean:
                unknown.append(key)
            return
        value = raw[raw_name]
        values[key] = transform(value) if transform else value

    take("title", ("title",))
    take("brief_description", ("briefDescription", "brief_description"))
    # Keep an unparsable remote deadline as raw text so mismatches stay readable.
    take("deadline", ("deadline",), transform=lambda v: normalize_deadline(v) or str(v))
    take("notebooks_enabled", ("hasScripts", "has_scripts"), normalize_bool_like, True)
    take("rules_required", ("rulesRequired", "rules_required"), normalize_bool_like, True)
    take(
        "code_competition",
        ("onlyAllowKernelSubmissions", "only_allow_kernel_submissions"),
        normalize_bool_like,
        True,
    )
    disable_raw = raw.get("disableSubmissions", raw.get("disable_submissions"))
    if disable_raw is None:
        values["submissions_enabled"] = None
        unknown.append("submissions_enabled")
    else:
        disable_value = normalize_bool_like(disable_raw)
        values["submissions_enabled"] = None if disable_value is None else not disable_value
    return values, unknown
