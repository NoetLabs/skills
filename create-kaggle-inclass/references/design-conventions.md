# 设计约定

本文件记录 `create-kaggle-inclass` 的固定约定，供脚本、文档和竞赛项目保持一致。

## 竞赛模式

标准课堂竞赛采用以下模式：

- 开启 Notebooks：`competition.notebooks_enabled: true`，对应创建元数据
  `disableKernels: false` 和 Settings 字段 `has_scripts: true`。
- 关闭 Code Competition：`competition.code_competition: false`，对应 Settings
  字段 `only_allow_kernel_submissions: false`。
- 参与者既可以运行 Kaggle Notebook，也可以直接上传 CSV 提交；Notebook
  不是强制提交方式。
- 主持人提供基线 Notebook：Launch 之前保持私有，Launch 之后再公开供参与者
  Copy & Edit，也可只把基线当作参考。

## 页面映射

标准页面 key、元数据源文件和 Kaggle 远端页面名固定如下：

| 页面 key | 元数据源文件 | Kaggle 页面名 | 页面标题 |
|---|---|---|---|
| `abstract` | `metadata/abstract.md` | `abstract` | 竞赛摘要 |
| `description` | `metadata/overview.md` | `description` | 竞赛概览 |
| `evaluation` | `metadata/evaluation.md` | `evaluation` | 评分方式 |
| `data-description` | `metadata/data.md` | `data-description` | 数据说明 |
| `rules` | `metadata/rules.md` | `rules` | 竞赛规则 |

同步到本地的文件统一放在 `host/pages/<页面名>.md`，即
`host/pages/description.md` 而不是 `host/pages/overview.md`。

本地页面名统一使用小写。写入远端前必须先执行
`kaggle competitions pages list <competition> --format json`：

- 页面已存在（大小写不敏感匹配）：使用 `kaggle competitions pages update`，
  并沿用远端实际名称（例如 Kaggle 保留的 `Description`）；
- 页面不存在：使用 `kaggle competitions pages create`；
- 不假设新创建的竞赛已经存在任何默认页面；
- 必需页面必须存在，允许额外页面（例如 FAQ、Prizes）；
- 大小写差异与远端多余页面只给 warning，不作为上线门禁。

## 基线 Notebook

- `baseline.visibility` 支持 `public` 和 `private`，默认 `private`。未上线的
  私有竞赛下，公开 Notebook 绑定 `competition_sources` 会被 Kaggle 以
  `403 SaveKernel` 拒绝。
- `baseline.visibility: public` 对应 `kernel-metadata.json` 中的
  `is_private: "false"`。
- Launch 前只要求基线在本地跑通；云端运行、输出校验与公开可见性记录在
  `verification.json` 的 `post_launch_checks`，只给 warning，不阻塞上线。
- 基线推送与运行验证只证明主持人侧链路可用；需要验证评分器时，可把基线
  生成的 `submission.csv` 作为 CSV Sandbox 提交。

## Settings 字段

`verification.json` 的 `manual_web_confirmed.web_settings` 使用规范化值，不直接要求
人工抄写网页文案：

| 规范字段 | 页面/API 含义 | 规范化值 |
|---|---|---|
| `notebooks_enabled` | Enable Notebooks / `has_scripts` | `true` / `false` |
| `rules_required` | Require Rules Agreement | `true` / `false` |
| `code_competition` | Code Competition / `only_allow_kernel_submissions` | `true` / `false` |
| `submissions_enabled` | Submissions / `disable_submissions` 取反 | `true` / `false` |
| `daily_submissions` | Daily Submissions | 整数 |
| `final_submissions` | Final Submissions | 整数 |
| `max_team_size` | Maximum Team Size | 整数 |
| `who_can_join` | Who Can Join | `link`、`anyone` 或 `email_list` |
| `dataset_license` | Dataset License | `CC0`、`CC-BY` 等短标识 |

`kaggle competitions settings get <competition> --json` 只用于自动比对
`title`、`briefDescription`、`deadline`；四个布尔字段一律在网页确认：

- `settings update` 对 `rules_required`、`only_allow_kernel_submissions` 等字段
  返回 403，`host/settings.json` 因此只写 `briefDescription` 与 `deadline`；
- `settings get --json` 会省略等于 proto 默认值的字段，被省略的布尔字段**不代表
  false**。回读把它们记入 `api_unknown_fields` 并给 warning，不参与比较；
- 只有 API 明确返回的布尔值才会与配置比对并报错。

`deadline` 必须写成显式 UTC（`Z` 或 `+00:00`），禁止无时区或非 UTC 偏移。页面发布
状态与内容继续由人工检查，因为 CLI list 投影不返回 `isPublished`。

## 数据角色

`data.train` 与 `data.test` 接受单个路径或路径列表，只用于声明文件角色；本 Skill
按角色逐文件校验并上传，**不做 schema 拼接或表关联**：

- 每个 train 文件必须含 `id_column` 与 `target_column`，标签为 0/1，ID 唯一非空，
  且同时包含两类、每类至少 2 行；
- 每个 test 文件必须含 `id_column`、不得含 `target_column`，ID 唯一非空；
- 同一角色内跨文件 ID 重复报错；所有 train/test/sample 文件必须出现在
  `data.public_files`；
- `sample_submission` 与 `solution` 的 ID 必须等于**全部 test 文件 ID 的并集**；
- 所有 train 文件的特征列必须一致，所有 test 文件的特征列必须一致，train 与 test
  的特征集合必须相同（仅顺序不同给 warning）；
- 生成的基线只读取单份 train/test；多文件时使用 `baseline.mode: custom` 并在
  `load_data()` 中自行合并；
- `metadata/data.md` 与 `data/public/data_dictionary.md` 必须提到每个声明的文件名
  以及 `id_column`／`target_column`，由 `check_ready.py --stage draft` 校验。

## 评测指标

`competition.metric.display_name` 必须与网页 `Host → Evaluation Metric` 中选择的
官方指标一致（CLI 无法设置指标）；`local_check` 是本 Skill 的内部键，只能取
`mcc`、`accuracy`、`auc`、`f1`、`logloss`、`rmse`、`mae`、`none`，其他值会被
`load_config()` 拒绝，避免拼写错误导致 MCC 专属校验被静默跳过。

| 常见官方指标（名称以网页下拉为准） | `local_check` | `perfect_score` | `zero_score` |
|---|---|---|---|
| Matthews Corrcoef | `mcc` | 1.0 | 0.0 |
| Accuracy | `accuracy` | 1.0 | 需确认（通常接近多数类占比） |
| Area Under ROC Curve | `auc` | 1.0 | 0.5 |
| F1 Score | `f1` | 1.0 | 需确认 |
| Log Loss | `logloss` | 0.0 | 需确认 |
| Root Mean Squared Error / Mean Absolute Error | `rmse` / `mae` | 0.0 | 需确认 |
| 其他 | `none` | 需确认 | 可选 |

`zero_score` 只在 `local_check: mcc` 时必需；其他指标缺失时跳过全零校验并给
warning。非 MCC 指标下 `check_submission.py --score` 会拒绝评分，除非显式加
`--allow-mcc-reference`。

## 报告来源

- `reports/remote-readback.json`：API 回读结果（`api_settings`、`api_unknown_fields`、
  `pages`、`files`、`solution`），由 `check_remote.py` / `check_ready.py` 写入；
- `reports/verification.json` 的 `manual_web_confirmed`：人工网页确认项、Sandbox 分数
  与 `web_settings`；
- `reports/verification.json` 的 `post_launch_checks`：Launch 之后的验收项（基线云端
  运行、输出、公开可见性），不阻塞上线。

## 依赖与版本

新竞赛项目由 `init_competition.py` 生成 `pyproject.toml`，通过 `uv sync`
安装运行依赖。最低支持 `kaggle>=2.2.6`，同时安装数据处理与基线所需依赖。
