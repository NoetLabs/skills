#!/usr/bin/env python3
"""Initialize an isolated, configurable Kaggle InClass competition project."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from string import Template

try:
    import yaml
except ModuleNotFoundError:
    # Initialization runs before the project (and its pyproject.toml) exists, so
    # `uv run` may start an environment without PyYAML. Re-exec with the one
    # dependency we need instead of failing on a meaningless import error.
    if os.environ.get("KAGGLE_INCLASS_BOOTSTRAPPED") == "1":
        sys.exit(
            "PyYAML is required to initialize a project. Run:\n"
            f"  uv run --with pyyaml python {Path(__file__).name} <arguments>"
        )
    uv = shutil.which("uv")
    if not uv:
        sys.exit(
            "PyYAML is required and uv was not found on PATH. Install PyYAML "
            "(pip install pyyaml) or uv, then rerun."
        )
    os.environ["KAGGLE_INCLASS_BOOTSTRAPPED"] = "1"
    os.execv(
        uv,
        [
            uv,
            "run",
            "--with",
            "pyyaml",
            "python",
            str(Path(__file__).resolve()),
            *sys.argv[1:],
        ],
    )

from _pages import resolve_metadata_pages

SKILL_DIR = Path(__file__).resolve().parents[1]
ASSETS = SKILL_DIR / "assets"

# Paths initialization creates. Existing entries anywhere else in the target
# (for example .agents/, .git/ or a README) are left untouched.
MANAGED_PATHS = (
    "competition.yaml",
    "data/source",
    "data/public",
    "data/private",
    "host/pages",
    "host/competition-metadata.json",
    "host/settings.json",
    "host/pages-manifest.json",
    "metadata",
    "notebooks/baseline",
    "reports/verification.json",
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", type=Path, required=True)
    parser.add_argument("--title", required=True)
    parser.add_argument("--slug", required=True)
    parser.add_argument("--brief", default="【请填写：一句话简介】")
    parser.add_argument("--deadline", default="【请填写：UTC 截止时间】")
    parser.add_argument("--kaggle-username", default="")
    return parser.parse_args()


def validate_args(args: argparse.Namespace) -> None:
    if not args.title.strip():
        raise ValueError("Title cannot be empty.")
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", args.slug):
        raise ValueError("Slug must contain lowercase letters, digits and single hyphens.")
    if "请填写" not in args.deadline:
        parsed = datetime.fromisoformat(args.deadline.replace("Z", "+00:00"))
        if parsed.utcoffset() is None or not args.deadline.endswith("Z"):
            raise ValueError("Deadline must be an ISO-8601 UTC value ending in Z.")
    if "/" in args.kaggle_username:
        raise ValueError("Kaggle username must not contain '/'.")
    if args.target.exists():
        collisions = [
            name for name in MANAGED_PATHS if (args.target / name).exists()
        ]
        if collisions:
            raise FileExistsError(
                f"Target already contains competition files: {collisions}. "
                "Remove them or initialize in another directory; an existing "
                "pyproject.toml is kept as is and unrelated entries are untouched."
            )


def render(text: str, values: dict[str, str]) -> str:
    for key, value in values.items():
        text = text.replace("{{" + key + "}}", value)
    return text


def default_competition_metadata() -> dict:
    return {
        "title": "INSERT_TITLE_HERE",
        "slug": "INSERT_SLUG_HERE",
        "briefDescription": "INSERT_BRIEF_DESCRIPTION_HERE",
        "privacy": "PUBLIC",
        "disableKernels": False,
        "hackathon": False,
        "cloneCompetitionId": None,
        "cloneExcludeCompetitionData": None,
        "clonePageNames": None,
        "licenseId": None,
        "organizationId": None,
        "numPrizes": None,
        "restrictLinkToEmailList": None,
        "reward": None,
    }


def load_metadata_template(target: Path) -> dict:
    """Prefer the official `kaggle competitions init` template when available."""
    metadata = default_competition_metadata()
    executable = shutil.which("kaggle")
    if not executable:
        return metadata
    host = target / "host"
    host.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        [executable, "competitions", "init", str(host)],
        cwd=target,
        text=True,
        capture_output=True,
        check=False,
    )
    metadata_path = host / "competition-metadata.json"
    if result.returncode != 0 or not metadata_path.is_file():
        return metadata
    try:
        official = json.loads(metadata_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return metadata
    if isinstance(official, dict):
        metadata.update(official)
    return metadata


SECTION_COMMENTS = {
    "competition": "竞赛基本信息与网页设置目标值",
    "data": "数据角色与文件清单（train/test 可写成列表，不做拼接）",
    "baseline": "基线 Notebook 设置",
}

FIELD_COMMENTS: dict[str, dict[str, str]] = {
    "competition": {
        "title": "竞赛中文标题",
        "slug": "唯一 slug：小写字母、数字与单连字符；创建远端竞赛后不可修改",
        "brief_description": "一句话简介，用于 abstract 与 overview 页面",
        "kaggle_username": "主持人 Kaggle 用户名，用于生成 Notebook id",
        "privacy": "PRIVATE（课堂默认）或 PUBLIC",
        "deadline": "必须写成显式 UTC，例如 2027-01-05T15:59:00Z（也接受 +00:00）；无时区或非 UTC 偏移会被拒绝",
        "metric": "评测指标；官方指标只能在网页 Host → Evaluation Metric 选择",
        "display_name": "官方指标显示名，必须与网页下拉中选的一致",
        "local_check": "内部键：mcc / accuracy / auc / f1 / logloss / rmse / mae / none",
        "perfect_score": "完美 Sandbox 提交应得的分数",
        "zero_score": "全零 Sandbox 提交应得的分数（仅 local_check: mcc 时必需）",
        "notebooks_enabled": "是否开启 Notebooks（网页确认）",
        "code_competition": "是否 Code Competition；课堂模式应为 false（网页确认）",
        "rules_required": "是否要求接受规则（网页确认）",
        "submissions_enabled": "是否允许提交（网页确认）",
        "daily_submissions": "每日提交次数（网页确认）",
        "final_submissions": "最终提交次数（网页确认）",
        "max_team_size": "团队人数上限（网页确认）",
        "who_can_join": "加入方式：link / anyone / email_list（网页确认）",
        "dataset_license": "数据集许可短标识，例如 CC0（网页确认）",
    },
    "data": {
        "task_type": "当前仅支持 binary",
        "id_column": "ID 列名",
        "target_column": "标签列名，取值 0/1",
        "usage_column": "Solution 的 Public/Private 划分列；Solution 省略该列时由 Kaggle 自动采样",
        "train": "训练文件：单个路径或路径列表",
        "test": "测试文件：单个路径或路径列表",
        "sample_submission": "提交格式示例；ID 必须覆盖全部 test ID",
        "solution": "私有答案文件；ID 必须覆盖全部 test ID",
        "public_files": "公开上传清单；data/public 出现未声明文件会报错",
    },
    "baseline": {
        "enabled": "是否生成与校验基线",
        "mode": "generated（使用模板）或 custom（自带 Notebook）",
        "visibility": "private（Launch 前默认；公开绑定私有竞赛会 403）或 public（Launch 后）",
        "model": "生成基线使用的模型",
        "notebook_title": "Notebook 标题，规范化后必须等于 notebook_slug",
        "notebook_slug": "Notebook slug，与标题对应",
    },
}


def dump_config_with_comments(config: dict) -> str:
    """Serialize the config with one-line field descriptions above key fields."""
    plain = yaml.safe_dump(config, allow_unicode=True, sort_keys=False, width=4096)
    lines: list[str] = []
    section: str | None = None
    for line in plain.splitlines():
        match = re.match(r"^(\s*)([A-Za-z_][A-Za-z0-9_]*):", line)
        if match:
            indent, key = match.groups()
            if not indent:
                section = key
                comment = SECTION_COMMENTS.get(key)
            else:
                comment = FIELD_COMMENTS.get(section or "", {}).get(key)
            if comment:
                lines.append(f"{indent}# {comment}")
        lines.append(line)
    commented = "\n".join(lines) + "\n"
    try:
        if yaml.safe_load(commented) != config:
            return plain
    except yaml.YAMLError:
        return plain
    return commented


def main() -> None:
    args = parse_args()
    validate_args(args)
    target = args.target.resolve()
    target.mkdir(parents=True, exist_ok=True)
    managed_top = {name.split("/", 1)[0] for name in MANAGED_PATHS} | {"pyproject.toml"}
    unrelated = sorted(
        item.name for item in target.iterdir() if item.name not in managed_top
    )
    if unrelated:
        print(f"Left untouched: {', '.join(unrelated)}")

    for relative in (
        "data/source",
        "data/public",
        "data/private",
        "host/pages",
        "metadata",
        "notebooks/baseline",
        "reports",
    ):
        (target / relative).mkdir(parents=True, exist_ok=True)
    # Keep the empty source/private directories in git so that a clone or clean
    # does not drop them; validate_data.py requires data/private to exist.
    for relative in ("data/source", "data/private"):
        (target / relative / ".gitkeep").write_text("", encoding="utf-8")

    notebook_title = args.slug.replace("-", " ").title() + " Baseline"
    config = yaml.safe_load((ASSETS / "competition.yaml").read_text(encoding="utf-8"))
    config["competition"].update(
        title=args.title,
        slug=args.slug,
        brief_description=args.brief,
        kaggle_username=args.kaggle_username,
        deadline=args.deadline,
    )
    config["baseline"]["notebook_title"] = notebook_title
    config["baseline"]["notebook_slug"] = f"{args.slug}-baseline"
    (target / "competition.yaml").write_text(
        dump_config_with_comments(config),
        encoding="utf-8",
    )
    project_pyproject = target / "pyproject.toml"
    if project_pyproject.is_file():
        print(f"Keeping existing {project_pyproject}")
    else:
        project_template = Template(
            (ASSETS / "pyproject.toml.tpl").read_text(encoding="utf-8")
        )
        project_pyproject.write_text(
            project_template.substitute(project_name=f"{args.slug}-competition"),
            encoding="utf-8",
        )

    values = {
        "title": args.title,
        "slug": args.slug,
        "brief": args.brief,
        "metric_display_name": config["competition"]["metric"]["display_name"],
        "id_column": config["data"]["id_column"],
        "target_column": config["data"]["target_column"],
        "train_file": config["data"]["train"],
        "test_file": config["data"]["test"],
        "sample_file": config["data"]["sample_submission"],
    }
    for source in sorted((ASSETS / "metadata-templates").glob("*.md")):
        content = render(source.read_text(encoding="utf-8"), values)
        (target / "metadata" / source.name).write_text(content, encoding="utf-8")

    pages = resolve_metadata_pages(target)
    for page in pages:
        shutil.copyfile(
            target / page["source"],
            target / page["host_file"],
        )
    (target / "host" / "pages-manifest.json").write_text(
        json.dumps({"pages": pages}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    data_dictionary = render(
        (ASSETS / "data_dictionary.md").read_text(encoding="utf-8"),
        {
            "train_file": config["data"]["train"],
            "test_file": config["data"]["test"],
            "sample_file": config["data"]["sample_submission"],
            "id_column": config["data"]["id_column"],
            "target_column": config["data"]["target_column"],
        },
    )
    (target / "data/public/data_dictionary.md").write_text(
        data_dictionary, encoding="utf-8"
    )
    shutil.copyfile(ASSETS / "verification.json", target / "reports/verification.json")

    metadata = load_metadata_template(target)
    metadata.update({
        "title": args.title,
        "slug": args.slug,
        "briefDescription": args.brief,
        "privacy": config["competition"]["privacy"],
        "disableKernels": not bool(
            config["competition"].get("notebooks_enabled", True)
        ),
    })
    (target / "host/competition-metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    settings = {"briefDescription": args.brief, "deadline": args.deadline}
    (target / "host/settings.json").write_text(
        json.dumps(settings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    print(f"Initialized competition project: {target}")
    print("Next steps:")
    print("1. Run `uv sync` in the project directory to install dependencies (kaggle>=2.2.6).")
    print("2. Edit competition.yaml and the Chinese files under metadata/.")
    print("3. Add public data and private/solution.csv, or provide reviewed prepare_data.py.")
    print("4. Run sync_project.py to synchronize finalized metadata and host inputs.")
    print("5. Run validate_data.py; do not create or launch a remote competition yet.")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, FileExistsError, OSError) as exc:
        print(f"Initialization failed: {exc}", file=sys.stderr)
        sys.exit(1)
