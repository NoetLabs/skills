# skills

本仓库存放可复用的 Agent Skills。每个 skill 是一个独立目录，目录里**只放会被复制到目标项目的内容**；开发与测试配置留在仓库根目录。

```text
skills/
├── pyproject.toml            # 仓库级开发/测试依赖（skills-dev）
├── uv.lock                   # 固定测试环境
├── tests/                    # 各 skill 的回归测试：tests/test_<skill>.py
└── create-kaggle-inclass/    # 交付内容：SKILL.md + assets/ + references/ + scripts/
```

## create-kaggle-inclass

主持人侧的 Kaggle InClass（课堂）表格竞赛流程：从零创建竞赛目录、校验数据、生成基线
Notebook、上传页面与数据、完成网页设置、验证评分器，直到上线。

**范围与边界**

- 只做主持人侧流程；不包含普通参赛者的邀请、接受 Rules、提交与上榜验收。
- 数据必须是二分类表格（标签 0/1，CSV 或 Parquet）。
- 默认开启 Notebooks、关闭 Code Competition：参与者直接上传 CSV 提交，Notebook 不是强制提交方式。
- 官方评分指标只能在 Kaggle 网页选择，CLI 无法设置。
- Launch 不可撤销，必须在所有检查通过后由用户当场明确确认。

### 准备条件

- [uv](https://docs.astral.sh/uv/)（脚本通过 `uv run` 执行）。
- 一个可以创建竞赛的 Kaggle 主持人账号；首次使用在项目目录内执行
  `uv run kaggle auth login` 自行登录，不要把 Token 交给 Agent。

### 安装

把 `create-kaggle-inclass/` 整个目录复制到项目的 skills 目录（例如
`.agents/skills/create-kaggle-inclass/`）。目录里的 27 个文件即全部交付内容。

### 使用

在项目里让 Agent 使用这个 skill（例如"用 create-kaggle-inclass 建一个课堂竞赛"）。
流程固定分 7 步，Agent 每步会先说明"这一步做什么、完成后你会得到什么"，需要你操作时
会贴出具体命令或清单，等你确认后再执行。

| 步骤 | 名称 | 需要你做 |
|---|---|---|
| 1/7 | 最小信息确认 | 提供竞赛中文标题（slug 由 Agent 生成，可改） |
| 2/7 | 生成模板与填充清单 | 按清单填写 `competition.yaml` 与模板文件 |
| 3/7 | 准备数据并校验 | 把公开数据与私有 `solution.csv` 放进目录 |
| 4/7 | 本地同步与基线 | 可选提供自定义基线 |
| 5/7 | 创建远端竞赛并上传 | 确认执行远端命令 |
| 6/7 | 网页人工检查点与 Solution | 在网页完成指标与设置 |
| 7/7 | Sandbox 验证与上线 | 当场确认上线 |

### 你需要编辑的文件

初始化后所有需要填写的位置都用 `【请填写：…】` 标出，其余文字都是可以直接发布的页面
内容；模板里不保留任何面向主持人的说明（那会随页面公开）。

| 文件 | 内容 |
|---|---|
| `competition.yaml` | 简介、UTC 截止时间、主持人用户名、指标、列名、数据文件名、各项网页设置的目标值 |
| `metadata/overview.md` | Overview / Description / Evaluation 三节 |
| `metadata/evaluation.md`、`metadata/data.md` | 评分方式、数据说明 |
| `metadata/rules.md` | 默认已可用，按课程需要改 |
| `data/public/data_dictionary.md` | 公开数据字典 |

数据文件放在 `data/public/`（公开）与 `data/private/`（私有答案）。`competition.yaml`
里大部分关键字段都带一行注释，说明含义与取值格式。

### 需要知道的约定

- **指标**：`competition.metric.display_name` 必须与网页 `Host → Evaluation Metric`
  选择的官方指标一致；`local_check` 只能取 `mcc`、`accuracy`、`auc`、`f1`、`logloss`、
  `rmse`、`mae`、`none`，拼错会直接报错。
- **多份数据**：`data.train` / `data.test` 可以写成路径列表，按角色声明并逐文件校验，
  不做拼接或表关联；生成的基线只读取单份 train/test，多文件时改用
  `baseline.mode: custom` 并自行实现 `load_data()`。
- **基线可见性**：上线前保持私有——未上线的私有竞赛下，公开 Notebook 绑定
  `competition_sources` 会被 Kaggle 以 `403 SaveKernel` 拒绝；上线后再公开。
- **网页设置**：Rules、Notebooks、Code Competition、Submissions、提交次数、团队人数、
  加入方式、许可证都需要在网页确认（CLI 更新部分字段会返回 403，回读也可能省略它们，
  省略不代表 false）。
- **门禁**：`check_ready.py --stage launch` 会自己执行一次只读远端回读，比对标题、
  简介、截止时间、页面、公开文件名与 Solution 状态，并检查人工确认项与 Sandbox 分数；
  基线云端运行与公开可见性属于上线后验收，不阻塞上线。

### 生成的竞赛项目结构

```text
<slug>/
├── competition.yaml
├── pyproject.toml            # 生成的依赖清单（kaggle>=2.2.6、pandas 等）
├── data/{source,public,private}/
├── metadata/{abstract,overview,evaluation,data,rules}.md
├── host/                     # CLI 创建与页面上传用的文件
├── notebooks/baseline/       # 基线 Notebook 与 push/ 推送目录
└── reports/                  # data-manifest.json、verification.json、remote-readback.json …
```

除初始化外，所有命令都在这个目录里用 `uv run` 执行（先 `uv sync`）。CLI 的精确顺序见
`create-kaggle-inclass/references/host-workflow.md`。

## 开发与测试

```bash
uv sync
uv run python -m unittest discover -s tests -v
```

测试用假的 `kaggle` 可执行文件模拟远端，覆盖目录初始化、模板与占位符约定、数据校验
（含多文件与答案泄露）、基线与 Sandbox 篡改、页面 upsert、远端回读与上线门禁。

## 新增 skill

- 新 skill 放在仓库根目录，与 `create-kaggle-inclass/` 平级；目录里只放交付内容。
- 测试放 `tests/test_<skill>.py`；用子目录时必须加 `__init__.py`，否则
  `unittest discover` 不会递归进去。
- 依赖加到根 `pyproject.toml`；skill 多了以后按 `[dependency-groups]` 分组
  （`uv sync --group <skill>`），避免某个 skill 的重依赖拖累其他。
- 不要在 skill 目录里放 `pyproject.toml`、`tests/` 或 `uv.lock`——它们会随 skill 被
  复制进目标项目。
