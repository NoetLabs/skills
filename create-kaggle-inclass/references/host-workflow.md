# 主持人 CLI 工作流

本参考只记录已验证的命令顺序。将 `$PROJECT` 替换为竞赛目录，将 `$COMP` 替换为 `competition.yaml` 中的 slug，将 `$SKILL_DIR` 替换为本 Skill 目录。所有远端成功状态都必须回读，并如实写入 `$PROJECT/reports/verification.json`。

## 1. 预检与本地验收

在 `$PROJECT` 目录内执行；该目录由 `init_competition.py` 生成了包含
`kaggle>=2.2.6` 及数据处理依赖的 `pyproject.toml`：

```bash
uv sync
uv run kaggle --version
uv run kaggle competitions --help
```

`check_ready.py` 会检查当前环境中的 Kaggle CLI 版本；低于 `2.2.6` 时停止并
重新执行 `uv sync`。

需要登录时，让用户自行完成：

```bash
uv run kaggle auth login
```

不要索取或写入 Token。如项目提供了经过审阅的 `prepare_data.py`，使用受控运行器并记录来源：

```bash
uv run python "$SKILL_DIR/scripts/run_prepare_data.py" \
  --project "$PROJECT" \
  --confirm-reviewed \
  --source-note "数据来源与版本说明" \
  --timeout 300
```

初始化并准备材料后执行：

```bash
uv run python "$SKILL_DIR/scripts/validate_data.py" --project "$PROJECT"
uv run python "$SKILL_DIR/scripts/sync_project.py" --project "$PROJECT"
uv run python "$SKILL_DIR/scripts/prepare_baseline.py" --project "$PROJECT"
uv run python "$PROJECT/notebooks/baseline/baseline.py"
uv run python "$SKILL_DIR/scripts/check_submission.py" \
  --project "$PROJECT" \
  --submission "$PROJECT/notebooks/baseline/output/submission.csv" \
  --score
uv run python "$SKILL_DIR/scripts/check_ready.py" \
  --project "$PROJECT" --stage draft
```

自定义基线可不执行生成的 `baseline.py`，但仍须注册元数据、检查 Notebook 并完成云端运行。

## 2. 创建未上线竞赛

先核对 slug。如果 `settings get` 返回已存在的竞赛，停止；如果是权限或网络错误，也不能据此判断 slug 可用。

```bash
uv run kaggle competitions settings get "$COMP" --json
```

确认不存在后创建：

```bash
uv run kaggle competitions create -p "$PROJECT/host"
uv run kaggle competitions settings get "$COMP" --json
```

创建成功后将 `remote_competition_created` 和实际回读确认的 `settings_readback_verified` 更新为 `true`。

`sync_project.py` 生成的 `host/settings.json` 只包含 CLI 可以稳定更新的字段：
`briefDescription` 与 `deadline`。Notebooks、Rules、Code Competition、Submissions
等布尔设置由 `settings update` 更新时可能返回 403，必须在网页设置并记录到
`verification.json` 的 `manual_web_confirmed.web_settings`：

```bash
uv run kaggle competitions settings update "$COMP" \
  -f "$PROJECT/host/settings.json" \
  --json
uv run kaggle competitions settings get "$COMP" --json
```

`settings get --json` 会省略等于 proto 默认值的字段；被省略的布尔字段**不代表
false**，回读会把它记为 unknown 并给 warning，需要网页确认。

## 3. 更新中文页面

已运行 `sync_project.py`，确保 `metadata/*.md`、主持人 JSON、
`host/pages/<页面名>.md` 与 `host/pages-manifest.json` 同步。本地页面名使用小写：
`abstract`、`description`、`evaluation`、`data-description`、`rules`。

不要假设新竞赛存在默认页面。`sync_pages.py` 会先执行
`pages list --format json`，对已存在页面执行 `update`，对不存在页面执行
`create`，并在完成后回读确认。Kaggle 可能保留默认的 `Description` 等大小写名称：
脚本按远端实际名称更新，不会尝试重命名或创建小写重复页，大小写差异只给 warning。

```bash
uv run python "$SKILL_DIR/scripts/sync_pages.py" --project "$PROJECT"
```

如需先查看将执行的命令：

```bash
uv run python "$SKILL_DIR/scripts/sync_pages.py" --project "$PROJECT" --dry-run
```

回读：

```bash
uv run kaggle competitions pages list "$COMP" --format json
uv run kaggle competitions pages list "$COMP" --page-name "description" --content
```

确认 `abstract`、`description`、`evaluation`、`data-description`、`rules` 均存在，
`description` 含 `## Overview` 和基线/CSV 提交说明，再记录
`pages_readback_verified: true`。

## 4. 上传公开数据

`data update` 整体替换公开文件集合，必须上传完整目录：

```bash
uv run kaggle competitions data update "$COMP" \
  -p "$PROJECT/data/public" \
  -m "更新公开竞赛数据"
uv run kaggle competitions files "$COMP" --page-size 100
```

将远端文件名与 `competition.yaml` 的 `data.public_files` 对比。出现隐藏答案、私有报告、未声明文件或 `.DS_Store` 时立即停止。确认后记录 `public_data_uploaded: true`。

随后执行只读回读校验，把设置、页面和公开文件与配置自动比对：

```bash
uv run python "$SKILL_DIR/scripts/check_remote.py" \
  --project "$PROJECT" --stage draft
```

结果写入 `reports/remote-readback.json`；有错误时先修复，不要继续到上线门禁。

## 5. 配置指标并上传 Solution

先暂停，让用户在网页选择 Kaggle 官方指标。实际确认后记录 `metric_configured: true`，再执行：

```bash
uv run kaggle competitions solution status "$COMP" --json
uv run kaggle competitions solution create "$COMP" \
  -p "$PROJECT/data/private/solution.csv"
uv run kaggle competitions solution status "$COMP"
```

等待并确认 `Ready: true`、`Kernels metric: true`、ID 列和 Public／Private 行数正确，再记录 `solution_ready: true`。

## 6. CSV Sandbox（评分器验证）

标准课堂模式关闭 Code Competition，主持人通过 CSV Sandbox 验证评分器与
Solution；这些提交不作为普通参赛者上榜记录。

```bash
uv run kaggle competitions submit "$COMP" \
  -f "$PROJECT/data/private/perfect_submission.csv" \
  -m "Sandbox：完美提交" --sandbox --wait 600

uv run kaggle competitions submit "$COMP" \
  -f "$PROJECT/data/private/zero_submission.csv" \
  -m "Sandbox：全零提交" --sandbox --wait 600

uv run kaggle competitions submit "$COMP" \
  -f "$PROJECT/data/private/random_submission.csv" \
  -m "Sandbox：随机提交" --sandbox --wait 600
```

把实际 Public 分数写入 `verification.json` 的 `manual_web_confirmed`（`perfect_sandbox_score`、`zero_sandbox_score`、`random_sandbox_score`）。MCC 完美提交必须为 `1.00000`，全零提交必须为 `0.00000`。

## 7. Notebook 基线（Launch 前私有，Launch 后再公开）

标准课堂模式不要求 Code Competition，参与者仍以 CSV 提交为主；基线 Notebook 作为
可选参考。未上线的私有竞赛下，公开 Notebook 绑定 `competition_sources` 会被 Kaggle
以 `403 SaveKernel` 拒绝，因此 Launch 之前保持私有。

Launch 前必须完成（`check_ready.py --stage local` 会校验）：本地运行
`notebooks/baseline/baseline.py`，`output/submission.csv` 与 sample 的列、行数和 ID
一致。

检查 `notebooks/baseline/kernel-metadata.json`：

- `id` 为 `主持人用户名/Notebook slug`；
- `title` 规范化后与 slug 完全一致，使用 ASCII 英文；
- `competition_sources` 仅为当前 `$COMP`；
- GPU、TPU、Internet 默认关闭；
- `code_file` 为 `baseline.ipynb`；
- `baseline.visibility: private` 时 `is_private` 为 `"true"`；
- Notebook 源码不得引用 `data/private/`、`solution.csv`、Sandbox 文件、验证报告或 Token。

以下步骤可选，记录在 `verification.json` 的 `post_launch_checks`，不阻塞 Launch。

云端私有运行：

```bash
uv run kaggle kernels push -p "$PROJECT/notebooks/baseline/push" -t 600
uv run kaggle kernels status "<KAGGLE_USER>/<KERNEL_SLUG>"
```

`notebooks/baseline/push/` 是 `prepare_baseline.py` 生成的干净 staging 目录，只包含
`baseline.ipynb` 和 `kernel-metadata.json`，不会把本地 `output/` 或
`kaggle_output/` 一起推送。

重复检查状态直到 `KernelWorkerStatus.COMPLETE` 后记录
`notebook_kernel_complete: true`，下载并检查输出：

```bash
uv run kaggle kernels files "<KAGGLE_USER>/<KERNEL_SLUG>"
uv run kaggle kernels output "<KAGGLE_USER>/<KERNEL_SLUG>" \
  -p "$PROJECT/notebooks/baseline/kaggle_output"
uv run python "$SKILL_DIR/scripts/check_submission.py" \
  --project "$PROJECT" \
  --submission "$PROJECT/notebooks/baseline/kaggle_output/submission.csv" \
  --score
```

确认输出格式、列、行数和 ID 均有效后记录 `notebook_output_valid: true`。

Launch 之后公开基线并验收可见性：

1. 把 `baseline.visibility` 改为 `public`，重跑 `prepare_baseline.py`（`is_private`
   变为 `"false"`）并重新推送；
2. 在竞赛页面（可在 Overview/Description 中链接基线）确认基线可见；
3. 用参与者视角检查入口显示 **Copy & Edit**，且 Notebook 不包含隐藏答案或私有文件；
4. 确认后记录 `baseline_visible_to_participants: true`。

如果改为公开并绑定竞赛仍返回 `403 SaveKernel`，改用不带 `competition_sources` 的
公开 Notebook，并在竞赛页面或 Discussion 中链接；不要因此阻塞已满足官方 Launch
Checklist 的上线。

如需要额外验证评分器，可把基线输出作为主持人 **CSV Sandbox** 提交：

```bash
uv run kaggle competitions submit "$COMP" \
  -f "$PROJECT/notebooks/baseline/kaggle_output/submission.csv" \
  -m "Sandbox：基线 CSV" --sandbox --wait 600
```

把实际 Public 分数记录到 `baseline_csv_sandbox_score`。该步骤是可选的，
不要求 `notebook_sandbox_complete`。标准模式不要把 Notebook 通过 `-k` 路径提交
当作 Sandbox；当前 CLI 的代码提交路径不会传递 `--sandbox`。

## 8. 发布页面与上线门禁

```bash
uv run python "$SKILL_DIR/scripts/sync_pages.py" \
  --project "$PROJECT" --publish
uv run kaggle competitions pages list "$COMP" --format json
```

根据实际网页状态更新 `verification.json` 的 `manual_web_confirmed`：
`pages_published`、`deadline_verified`、`launch_checklist_passed`、Sandbox 分数，以及
`web_settings` 中的全部人工字段（`notebooks_enabled`、`rules_required`、
`code_competition`、`submissions_enabled`、`daily_submissions`、`final_submissions`、
`max_team_size`、`who_can_join`、`dataset_license`）。标题、简介、截止时间由回读
自动比对，不要手工抄写。执行：

```bash
uv run python "$SKILL_DIR/scripts/check_ready.py" \
  --project "$PROJECT" --stage launch
```

`check_ready.py --stage launch` 会自己执行一次只读远端回读（写入
`reports/remote-readback.json`），再检查标题/简介/截止时间、页面是否存在（大小写
不敏感）、公开文件名、Solution 状态和人工网页设置。API 未返回的布尔设置只给
warning 并要求网页确认；基线云端运行与公开可见性属于 `post_launch_checks`，只给
warning，不阻塞 Launch。需要单独查看远端状态时可运行 `check_remote.py --stage launch`。

全部通过后，再向用户请求当场“确认上线”。只有收到该确认才执行：

```bash
uv run kaggle competitions launch "$COMP"
```

Launch 后立即回读：

```bash
uv run kaggle competitions list --group hosted --format json
uv run kaggle competitions settings get "$COMP" --json
uv run kaggle competitions solution status "$COMP"
uv run kaggle competitions files "$COMP" --page-size 100
```

不要额外给 hosted 列表添加 slug 搜索过滤。重点复核实际截止时间；若改变，暂停邀请并报告。
