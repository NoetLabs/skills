from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
SKILL_DIR = REPO_ROOT / "create-kaggle-inclass"
SCRIPTS = SKILL_DIR / "scripts"
sys.path.insert(0, str(SCRIPTS))

from _common import (  # noqa: E402
    expected_api_settings,
    extract_api_settings,
    normalize_deadline,
    normalize_int_like,
    validate_deadline_value,
)

# Host-facing wording that must never appear inside a published page.
HOST_ONLY_PHRASES = (
    "主持人",
    "竞赛上线后",
    "直接在本文件",
    "不得在本文件中",
    "在此逐个列出",
    "页面文字不构成",
)


def run_script(name: str, *args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPTS / name), *args],
        text=True,
        capture_output=True,
        check=False,
        env=env,
    )


def create_project(root: Path, with_usage: bool = True) -> Path:
    project = root / "project"
    result = run_script(
        "init_competition.py",
        "--target",
        str(project),
        "--title",
        "课堂测试竞赛",
        "--slug",
        "class-test",
        "--brief",
        "用于回归测试的课堂竞赛",
        "--deadline",
        "2027-01-05T15:59:00Z",
        "--kaggle-username",
        "tester",
    )
    if result.returncode != 0:
        raise AssertionError(result.stdout + result.stderr)

    rng = np.random.default_rng(7)
    train = pd.DataFrame({
        "id": range(60),
        "x": rng.normal(size=60),
        "target": [0, 1] * 30,
    })
    test = pd.DataFrame({"id": range(1000, 1020), "x": rng.normal(size=20)})
    sample = pd.DataFrame({"id": test["id"], "target": 0})
    solution = pd.DataFrame({
        "id": test["id"],
        "target": [0, 1] * 10,
        "Usage": ["Public"] * 10 + ["Private"] * 10,
    })
    if not with_usage:
        solution = solution[["id", "target"]]
    train.to_csv(project / "data/public/train.csv", index=False)
    test.to_csv(project / "data/public/test.csv", index=False)
    sample.to_csv(project / "data/public/sample_submission.csv", index=False)
    solution.to_csv(project / "data/private/solution.csv", index=False)

    config_path = project / "competition.yaml"
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    config["competition"]["brief_description"] = "用于回归测试的课堂竞赛"
    config_path.write_text(
        yaml.safe_dump(config, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    return project


def core_metadata_pages(project: Path) -> None:
    paths = [project / "metadata" / f"{name}.md" for name in ("abstract", "overview", "evaluation", "data", "rules")]
    paths.append(project / "data/public/data_dictionary.md")
    for path in paths:
        text = path.read_text(encoding="utf-8")
        for marker in ("请填写", "请在此", "请主持人"):
            text = text.replace(marker, "已完成")
        path.write_text(text, encoding="utf-8")
    config_path = project / "competition.yaml"
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    config["competition"]["kaggle_username"] = "tester"
    config_path.write_text(
        yaml.safe_dump(config, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )


class WorkflowTests(unittest.TestCase):
    def test_page_mapping_and_optional_extra_page(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = create_project(Path(tmp))
            self.assertTrue((project / "host/pages/description.md").is_file())
            self.assertFalse((project / "host/pages/overview.md").exists())
            manifest = json.loads(
                (project / "host/pages-manifest.json").read_text(encoding="utf-8")
            )
            self.assertEqual(
                [page["page_name"] for page in manifest["pages"]],
                ["abstract", "description", "evaluation", "data-description", "rules"],
            )

            (project / "metadata/faq.md").write_text("# FAQ\n\n内容\n", encoding="utf-8")
            result = run_script("sync_project.py", "--project", str(project))
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            manifest = json.loads(
                (project / "host/pages-manifest.json").read_text(encoding="utf-8")
            )
            names = [page["page_name"] for page in manifest["pages"]]
            self.assertIn("faq", names)
            self.assertTrue((project / "host/pages/faq.md").is_file())

    def test_two_column_solution_and_warnings(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = create_project(Path(tmp), with_usage=False)
            result = run_script("validate_data.py", "--project", str(project))
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            manifest = json.loads(
                (project / "reports/data-manifest.json").read_text(encoding="utf-8")
            )
            self.assertEqual(manifest["solution_usage_mode"], "auto_sampled")

            score = run_script(
                "check_submission.py",
                "--project",
                str(project),
                "--submission",
                str(project / "data/private/perfect_submission.csv"),
                "--score",
            )
            self.assertEqual(score.returncode, 0, score.stdout + score.stderr)
            self.assertIn("MCC (All): 1.000000", score.stdout)

    def test_public_baseline_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = create_project(Path(tmp))
            self.assertEqual(run_script("sync_project.py", "--project", str(project)).returncode, 0)
            self.assertEqual(run_script("validate_data.py", "--project", str(project)).returncode, 0)
            result = run_script("prepare_baseline.py", "--project", str(project))
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            metadata = json.loads(
                (project / "notebooks/baseline/kernel-metadata.json").read_text(encoding="utf-8")
            )
            self.assertEqual(metadata["is_private"], "true")
            manifest = json.loads(
                (project / "reports/baseline-manifest.json").read_text(encoding="utf-8")
            )
            self.assertEqual(manifest["visibility"], "private")
            self.assertEqual(
                sorted(path.name for path in (project / "notebooks/baseline/push").iterdir()),
                ["baseline.ipynb", "kernel-metadata.json"],
            )

    def test_check_remote_and_launch_gate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project = create_project(root)
            core_metadata_pages(project)
            self.assertEqual(run_script("sync_project.py", "--project", str(project)).returncode, 0)
            self.assertEqual(run_script("validate_data.py", "--project", str(project)).returncode, 0)
            self.assertEqual(run_script("prepare_baseline.py", "--project", str(project)).returncode, 0)
            baseline_py = project / "notebooks/baseline/baseline.py"
            baseline_run = subprocess.run(
                [sys.executable, str(baseline_py)],
                cwd=project,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(baseline_run.returncode, 0, baseline_run.stdout + baseline_run.stderr)

            config = yaml.safe_load((project / "competition.yaml").read_text(encoding="utf-8"))
            api_settings = expected_api_settings(config)
            pages = [
                page["page_name"]
                for page in json.loads(
                    (project / "host/pages-manifest.json").read_text(encoding="utf-8")
                )["pages"]
            ]
            files = sorted(config["data"]["public_files"])
            # Mimic real CLI output: boolean settings are omitted entirely and the
            # deadline carries milliseconds.
            fake_settings = {
                "title": api_settings["title"],
                "briefDescription": api_settings["brief_description"],
                "deadline": api_settings["deadline"].replace("Z", ".000Z"),
            }
            bin_dir = root / "bin"
            bin_dir.mkdir()
            fake_kaggle = bin_dir / "kaggle"
            fake_kaggle.write_text(
                textwrap.dedent(
                    f"""\
                    #!{sys.executable}
                    import json, sys
                    args = sys.argv[1:]
                    if "settings" in args:
                        print({json.dumps(fake_settings)!r})
                    elif "pages" in args:
                        print(json.dumps([{{"name": name}} for name in {pages!r}]))
                    elif "files" in args:
                        print(json.dumps([{{"name": name}} for name in {files!r}]))
                    elif "solution" in args:
                        print(json.dumps({{"ready": True}}))
                    else:
                        print("{{}}")
                    """
                ),
                encoding="utf-8",
            )
            fake_kaggle.chmod(fake_kaggle.stat().st_mode | stat.S_IEXEC)
            env = os.environ.copy()
            env["PATH"] = f"{bin_dir}:{env.get('PATH', '')}"

            remote = run_script(
                "check_remote.py", "--project", str(project), "--stage", "launch", env=env
            )
            self.assertEqual(remote.returncode, 0, remote.stdout + remote.stderr)
            readback = json.loads(
                (project / "reports/remote-readback.json").read_text(encoding="utf-8")
            )
            self.assertTrue(readback["ok"])
            self.assertEqual(
                sorted(readback["api_unknown_fields"]),
                ["code_competition", "notebooks_enabled", "rules_required", "submissions_enabled"],
            )
            self.assertEqual(readback["files"], files)
            self.assertIn("not reported by the API", remote.stdout)

            verification_path = project / "reports/verification.json"
            verification = json.loads(verification_path.read_text(encoding="utf-8"))
            manual = verification["manual_web_confirmed"]
            for flag in (
                "remote_competition_created",
                "settings_readback_verified",
                "pages_readback_verified",
                "public_data_uploaded",
                "metric_configured",
                "solution_ready",
                "deadline_verified",
                "pages_published",
            ):
                manual[flag] = True
            manual["web_settings"].update({
                "notebooks_enabled": True,
                "rules_required": True,
                "code_competition": False,
                "submissions_enabled": True,
                "daily_submissions": 2,
                "final_submissions": 1,
                "max_team_size": 2,
                "who_can_join": "Only people with a link",
                "dataset_license": "CC0: Public Domain",
            })
            manual["perfect_sandbox_score"] = "1.00000"
            manual["zero_sandbox_score"] = 0.0
            manual["random_sandbox_score"] = "0.25"
            verification_path.write_text(json.dumps(verification, ensure_ascii=False, indent=2), encoding="utf-8")

            # The launch checklist flag is still a hard gate.
            blocked = run_script(
                "check_ready.py", "--project", str(project), "--stage", "launch", env=env
            )
            self.assertNotEqual(blocked.returncode, 0)
            self.assertIn("launch_checklist_passed", blocked.stdout)
            # Baseline cloud run and visibility are post-launch warnings only.
            self.assertIn("Post-launch check pending", blocked.stdout)

            manual["launch_checklist_passed"] = True
            verification_path.write_text(json.dumps(verification, ensure_ascii=False, indent=2), encoding="utf-8")
            ready = run_script(
                "check_ready.py", "--project", str(project), "--stage", "launch", env=env
            )
            self.assertEqual(ready.returncode, 0, ready.stdout + ready.stderr)

    def test_sync_pages_creates_then_updates_existing_pages(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project = create_project(root)
            self.assertEqual(run_script("sync_project.py", "--project", str(project)).returncode, 0)
            state_path = root / "pages-state.json"
            log_path = root / "kaggle-log.jsonl"
            state_path.write_text("[]", encoding="utf-8")
            bin_dir = root / "bin"
            bin_dir.mkdir()
            fake_kaggle = bin_dir / "kaggle"
            fake_kaggle.write_text(
                textwrap.dedent(
                    f"""\
                    #!{sys.executable}
                    import json, sys
                    from pathlib import Path
                    args = sys.argv[1:]
                    state_path = Path({str(state_path)!r})
                    log_path = Path({str(log_path)!r})
                    state = json.loads(state_path.read_text())
                    if args[:3] == ["competitions", "pages", "list"]:
                        print(json.dumps([{{"name": name}} for name in state]))
                    else:
                        with log_path.open("a", encoding="utf-8") as handle:
                            handle.write(json.dumps(args) + "\\n")
                        action = args[2]
                        name = args[args.index("--page-name") + 1]
                        if action == "create":
                            state.append(name)
                            state_path.write_text(json.dumps(state))
                        print(action + " " + name)
                    """
                ),
                encoding="utf-8",
            )
            fake_kaggle.chmod(fake_kaggle.stat().st_mode | stat.S_IEXEC)
            env = os.environ.copy()
            env["PATH"] = f"{bin_dir}:{env.get('PATH', '')}"

            first = run_script("sync_pages.py", "--project", str(project), env=env)
            self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
            commands = [
                json.loads(line)
                for line in log_path.read_text(encoding="utf-8").splitlines()
            ]
            self.assertEqual({command[2] for command in commands}, {"create"})
            self.assertEqual(len(commands), 5)

            log_path.unlink()
            second = run_script(
                "sync_pages.py", "--project", str(project), "--publish", env=env
            )
            self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
            commands = [
                json.loads(line)
                for line in log_path.read_text(encoding="utf-8").splitlines()
            ]
            self.assertEqual({command[2] for command in commands}, {"update"})
            self.assertTrue(all("--publish" in command for command in commands))

            # --unpublish on new pages must not pass unsupported flag to create.
            state_path.write_text("[]", encoding="utf-8")
            log_path.unlink()
            third = run_script(
                "sync_pages.py", "--project", str(project), "--unpublish", env=env
            )
            self.assertEqual(third.returncode, 0, third.stdout + third.stderr)
            commands = [
                json.loads(line)
                for line in log_path.read_text(encoding="utf-8").splitlines()
            ]
            self.assertEqual({command[2] for command in commands}, {"create"})
            self.assertTrue(all("--unpublish" not in command for command in commands))
            sync_report = json.loads(
                (project / "reports/pages-sync.json").read_text(encoding="utf-8")
            )
            self.assertTrue(sync_report["ok"])
            self.assertTrue(any("note" in result for result in sync_report["results"]))

            # dry-run still queries remote state and reports the real action.
            fourth = run_script(
                "sync_pages.py", "--project", str(project), "--dry-run", env=env
            )
            self.assertEqual(fourth.returncode, 0, fourth.stdout + fourth.stderr)
            self.assertIn("would be updated", fourth.stdout)

            # A remote default page named "Description" must be updated in place.
            state_path.write_text(json.dumps(["Description"]), encoding="utf-8")
            log_path.unlink()
            fifth = run_script("sync_pages.py", "--project", str(project), env=env)
            self.assertEqual(fifth.returncode, 0, fifth.stdout + fifth.stderr)
            commands = [
                json.loads(line)
                for line in log_path.read_text(encoding="utf-8").splitlines()
            ]
            description_command = next(
                command
                for command in commands
                if command[command.index("--page-name") + 1].lower() == "description"
            )
            self.assertEqual(description_command[2], "update")
            self.assertEqual(
                description_command[description_command.index("--page-name") + 1],
                "Description",
            )

    def test_prepare_data_runner_requires_review_confirmation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = create_project(Path(tmp))
            (project / "prepare_data.py").write_text(
                "print('prepared')\n", encoding="utf-8"
            )
            refused = run_script(
                "run_prepare_data.py",
                "--project",
                str(project),
                "--source-note",
                "test fixture",
            )
            self.assertNotEqual(refused.returncode, 0)
            self.assertIn("confirm-reviewed", refused.stderr)
            allowed = run_script(
                "run_prepare_data.py",
                "--project",
                str(project),
                "--confirm-reviewed",
                "--source-note",
                "test fixture",
            )
            self.assertEqual(allowed.returncode, 0, allowed.stdout + allowed.stderr)
            report = json.loads(
                (project / "reports/prepare-data-run.json").read_text(encoding="utf-8")
            )
            self.assertEqual(report["return_code"], 0)
            self.assertEqual(report["source_note"], "test fixture")

    def test_deadline_and_settings_normalization_helpers(self) -> None:
        expected = "2027-01-05T15:59:00Z"
        for raw in (
            "2027-01-05T15:59:00Z",
            "2027-01-05T15:59:00.000Z",
            "2027-01-05T15:59:00.000+00:00Z",
            "2027-01-05T23:59:00.000+08:00Z",
        ):
            self.assertEqual(normalize_deadline(raw), expected, raw)
        self.assertIsNone(normalize_deadline("2027-01-05 23:59"))
        with self.assertRaises(ValueError):
            validate_deadline_value("2027-01-05T23:59:00")
        with self.assertRaises(ValueError):
            validate_deadline_value("2027-01-05T23:59:00+08:00")
        self.assertEqual(normalize_int_like(2.0), 2)
        self.assertEqual(normalize_int_like("2"), 2)

        raw = {
            "title": "T",
            "briefDescription": "B",
            "deadline": "2027-01-05T15:59:00.000Z",
            "hasScripts": True,
        }
        values, unknown = extract_api_settings(raw)
        self.assertTrue(values["notebooks_enabled"])
        self.assertIsNone(values["rules_required"])
        self.assertIsNone(values["code_competition"])
        self.assertIsNone(values["submissions_enabled"])
        self.assertEqual(
            sorted(unknown), ["code_competition", "rules_required", "submissions_enabled"]
        )
        # An unparsable remote deadline keeps its raw text for readable errors.
        broken, _ = extract_api_settings({"deadline": "2027-01-05 15:59"})
        self.assertEqual(broken["deadline"], "2027-01-05 15:59")

    def test_public_auxiliary_file_warns_without_blocking(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = create_project(Path(tmp))
            solution = pd.read_csv(project / "data/private/solution.csv")
            solution[["id", "target"]].to_csv(
                project / "data/public/extra_labels.csv", index=False
            )
            config_path = project / "competition.yaml"
            config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
            config["data"]["public_files"].append("extra_labels.csv")
            config_path.write_text(
                yaml.safe_dump(config, allow_unicode=True, sort_keys=False),
                encoding="utf-8",
            )
            result = run_script("validate_data.py", "--project", str(project))
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("Auxiliary public files need manual confirmation", result.stdout)

    def test_unknown_local_check_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = create_project(Path(tmp))
            config_path = project / "competition.yaml"
            config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
            config["competition"]["metric"]["local_check"] = "matthews"
            config_path.write_text(
                yaml.safe_dump(config, allow_unicode=True, sort_keys=False),
                encoding="utf-8",
            )
            result = run_script("validate_data.py", "--project", str(project))
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("local_check must be one of", result.stdout)

    def test_page_templates_are_editable_and_rules_are_ready(self) -> None:
        templates = SKILL_DIR / "assets/metadata-templates"
        overview = (templates / "overview.md").read_text(encoding="utf-8")
        for section in ("## Overview", "## Description", "## Evaluation"):
            self.assertIn(section, overview)
        self.assertIn("请填写", overview)
        rules = (templates / "rules.md").read_text(encoding="utf-8")
        for marker in ("{{", "TODO", "请填写", "请在此", "请主持人"):
            self.assertNotIn(marker, rules)

    def test_initialized_project_keeps_empty_data_directories(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = create_project(Path(tmp))
            self.assertTrue((project / "data/source/.gitkeep").is_file())
            self.assertTrue((project / "data/private/.gitkeep").is_file())

    def test_templates_mark_fill_ins_unambiguously(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "project"
            # Bare initialization: no brief, so the rendered placeholders in
            # abstract.md and overview.md must use the same marker form.
            result = run_script(
                "init_competition.py",
                "--target",
                str(project),
                "--title",
                "统一约定",
                "--slug",
                "marker-demo",
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            paths = [
                project / "metadata" / f"{name}.md"
                for name in ("abstract", "overview", "evaluation", "data", "rules")
            ]
            paths.append(project / "data/public/data_dictionary.md")
            for path in paths:
                text = path.read_text(encoding="utf-8")
                for line in text.splitlines():
                    if "请填写" in line:
                        self.assertIn("【请填写：", line, f"{path}: {line}")
                # Host-facing notes must never ship inside published pages.
                for phrase in HOST_ONLY_PHRASES:
                    self.assertNotIn(phrase, text, f"{path}: {phrase}")

    def test_generated_config_documents_key_fields(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "project"
            result = run_script(
                "init_competition.py",
                "--target",
                str(project),
                "--title",
                "注释测试",
                "--slug",
                "comment-demo",
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            text = (project / "competition.yaml").read_text(encoding="utf-8")
            self.assertIn("# 必须写成显式 UTC", text)
            self.assertIn("2027-01-05T15:59:00Z", text)
            self.assertIn("# 唯一 slug", text)
            config = yaml.safe_load(text)
            self.assertEqual(config["competition"]["slug"], "comment-demo")
            self.assertEqual(config["data"]["train"], "train.csv")

    def test_init_keeps_existing_pyproject(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project = root / "project"
            project.mkdir()
            existing = '[project]\nname = "mine"\nversion = "9.9.9"\n'
            (project / "pyproject.toml").write_text(existing, encoding="utf-8")
            result = run_script(
                "init_competition.py",
                "--target",
                str(project),
                "--title",
                "沿用测试",
                "--slug",
                "keep-pyproject",
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("Keeping existing", result.stdout)
            self.assertEqual(
                (project / "pyproject.toml").read_text(encoding="utf-8"), existing
            )
            self.assertTrue((project / "competition.yaml").is_file())

    def test_init_ignores_unrelated_entries_and_never_writes_into_agents(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project = root / "workspace"
            (project / ".agents/skills/demo").mkdir(parents=True)
            (project / ".agents/skills/demo/SKILL.md").write_text("skill", encoding="utf-8")
            (project / "README.md").write_text("readme", encoding="utf-8")
            before = sorted(
                path.relative_to(project).as_posix()
                for path in (project / ".agents").rglob("*")
            )
            result = run_script(
                "init_competition.py",
                "--target",
                str(project),
                "--title",
                "工作区初始化",
                "--slug",
                "workspace-demo",
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("Left untouched", result.stdout)
            self.assertTrue((project / "competition.yaml").is_file())
            after = sorted(
                path.relative_to(project).as_posix()
                for path in (project / ".agents").rglob("*")
            )
            self.assertEqual(before, after)
            self.assertEqual(
                (project / ".agents/skills/demo/SKILL.md").read_text(encoding="utf-8"),
                "skill",
            )

    def test_init_refuses_existing_competition_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project = root / "project"
            (project / "metadata").mkdir(parents=True)
            (project / "metadata/overview.md").write_text("mine", encoding="utf-8")
            result = run_script(
                "init_competition.py",
                "--target",
                str(project),
                "--title",
                "拒绝测试",
                "--slug",
                "refuse-demo",
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("already contains competition files", result.stderr)

    def test_init_reports_missing_pyyaml(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fake = root / "fake"
            fake.mkdir()
            (fake / "yaml.py").write_text(
                "raise ModuleNotFoundError(\"No module named 'yaml'\")\n",
                encoding="utf-8",
            )
            env = os.environ.copy()
            env["PYTHONPATH"] = str(fake)
            env["KAGGLE_INCLASS_BOOTSTRAPPED"] = "1"
            result = run_script(
                "init_competition.py",
                "--target",
                str(root / "project"),
                "--title",
                "缺依赖",
                "--slug",
                "no-yaml",
                env=env,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("PyYAML is required", result.stderr)

    def _make_multi_file_project(self, root: Path) -> Path:
        project = create_project(root)
        public = project / "data/public"
        (public / "train.csv").unlink()
        (public / "test.csv").unlink()
        rng = np.random.default_rng(11)
        for name, ids in (("train_a.csv", range(0, 30)), ("train_b.csv", range(30, 60))):
            pd.DataFrame({
                "id": list(ids),
                "x": rng.normal(size=len(ids)),
                "target": [0, 1] * (len(ids) // 2),
            }).to_csv(public / name, index=False)
        test_ids = list(range(1000, 1010)) + list(range(2000, 2010))
        for name, ids in (("test_a.csv", test_ids[:10]), ("test_b.csv", test_ids[10:])):
            pd.DataFrame({"id": ids, "x": rng.normal(size=len(ids))}).to_csv(
                public / name, index=False
            )
        pd.DataFrame({"id": test_ids, "target": 0}).to_csv(
            public / "sample_submission.csv", index=False
        )
        pd.DataFrame({
            "id": test_ids,
            "target": [0, 1] * 10,
            "Usage": ["Public"] * 10 + ["Private"] * 10,
        }).to_csv(project / "data/private/solution.csv", index=False)
        config_path = project / "competition.yaml"
        config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
        config["data"]["train"] = ["train_a.csv", "train_b.csv"]
        config["data"]["test"] = ["test_a.csv", "test_b.csv"]
        config["data"]["public_files"] = [
            "train_a.csv",
            "train_b.csv",
            "test_a.csv",
            "test_b.csv",
            "sample_submission.csv",
            "data_dictionary.md",
        ]
        config_path.write_text(
            yaml.safe_dump(config, allow_unicode=True, sort_keys=False),
            encoding="utf-8",
        )
        return project

    def test_multiple_train_and_test_files_by_role(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = self._make_multi_file_project(Path(tmp))
            result = run_script("validate_data.py", "--project", str(project))
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            manifest = json.loads(
                (project / "reports/data-manifest.json").read_text(encoding="utf-8")
            )
            self.assertEqual(manifest["tables"]["train"]["files"], 2)
            self.assertEqual(manifest["tables"]["test"]["files"], 2)
            perfect = pd.read_csv(project / "data/private/perfect_submission.csv")
            self.assertEqual(len(perfect), 20)
            self.assertEqual(
                set(perfect["id"]),
                set(range(1000, 1010)) | set(range(2000, 2010)),
            )

    def test_duplicate_ids_across_test_files_are_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = self._make_multi_file_project(Path(tmp))
            frame = pd.read_csv(project / "data/public/test_b.csv")
            frame.loc[0, "id"] = 1000
            frame.to_csv(project / "data/public/test_b.csv", index=False)
            result = run_script("validate_data.py", "--project", str(project))
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("appear in more than one file", result.stdout)

    def test_generated_baseline_requires_single_train_and_test(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = self._make_multi_file_project(Path(tmp))
            self.assertEqual(run_script("validate_data.py", "--project", str(project)).returncode, 0)
            result = run_script("prepare_baseline.py", "--project", str(project))
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("baseline.mode: custom", result.stderr)

    def test_data_docs_must_match_declared_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = create_project(Path(tmp))
            core_metadata_pages(project)
            config_path = project / "competition.yaml"
            config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
            config["data"]["train"] = "train_v2.csv"
            config["data"]["public_files"] = [
                "train_v2.csv",
                "test.csv",
                "sample_submission.csv",
                "data_dictionary.md",
            ]
            config_path.write_text(
                yaml.safe_dump(config, allow_unicode=True, sort_keys=False),
                encoding="utf-8",
            )
            (project / "data/public/train_v2.csv").write_text(
                (project / "data/public/train.csv").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            (project / "data/public/train.csv").unlink()
            result = run_script("check_ready.py", "--project", str(project), "--stage", "draft")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("does not mention", result.stdout)
            self.assertIn("train_v2.csv", result.stdout)

    def test_baseline_staging_extra_file_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = create_project(Path(tmp))
            core_metadata_pages(project)
            self.assertEqual(run_script("sync_project.py", "--project", str(project)).returncode, 0)
            self.assertEqual(run_script("validate_data.py", "--project", str(project)).returncode, 0)
            self.assertEqual(run_script("prepare_baseline.py", "--project", str(project)).returncode, 0)
            (project / "notebooks/baseline/push/notes.txt").write_text("x", encoding="utf-8")
            result = run_script("check_ready.py", "--project", str(project), "--stage", "local")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Baseline staging directory must contain exactly", result.stdout)

    def test_readiness_regenerates_sandbox_submissions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = create_project(Path(tmp))
            self.assertEqual(run_script("validate_data.py", "--project", str(project)).returncode, 0)
            perfect_path = project / "data/private/perfect_submission.csv"
            solution = pd.read_csv(project / "data/private/solution.csv")
            frame = pd.read_csv(perfect_path)
            frame.loc[0, "target"] = 1 - int(frame.loc[0, "target"])
            frame.to_csv(perfect_path, index=False)
            run_script("check_ready.py", "--project", str(project), "--stage", "local")
            restored = pd.read_csv(perfect_path)
            self.assertEqual(
                restored.sort_values("id")["target"].tolist(),
                solution.sort_values("id")["target"].tolist(),
            )

    def test_unsafe_public_path_reports_error_without_traceback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = create_project(Path(tmp))
            config_path = project / "competition.yaml"
            config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
            config["data"]["public_files"].append("../secret.csv")
            config_path.write_text(
                yaml.safe_dump(config, allow_unicode=True, sort_keys=False),
                encoding="utf-8",
            )
            result = run_script("check_ready.py", "--project", str(project), "--stage", "draft")
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("Traceback", result.stderr)
            self.assertIn("Invalid public file path", result.stdout)


if __name__ == "__main__":
    unittest.main()
