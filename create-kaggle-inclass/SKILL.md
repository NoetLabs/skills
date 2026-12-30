---
name: create-kaggle-inclass
description: 创建、校验并上线 Kaggle InClass 表格竞赛，默认开启 Notebooks、关闭 Code Competition，支持多文件公开数据、私有隐藏答案、中文竞赛页面、主持人 CSV Sandbox，以及 Launch 后可公开的基线 Notebook。用户要求初始化、创建、上传、验证、准备基线或上线 Kaggle 课堂竞赛时使用；仅做主持人侧流程，不包含普通参赛者实际上榜验收或 GitHub Actions。
---

# 创建 Kaggle InClass 竞赛

## 向导协议

本 Skill 固定分 7 步推进。步骤 1 只做确认，不执行命令；步骤 2–7 按同一节奏：

1. 开始时播报 `【步骤 n/7】<步骤名>`，先照读该步骤开头的“这一步做什么／完成后你会得到”，
   再说明需要你提供或确认的内容。
2. 执行本步命令，把关键输出贴给你。
3. 需要你编辑文件时，明确列出**改哪个文件、哪一节**，等你改完再继续。
4. 结束时播报 `✅ 步骤 n/7 完成：<产出：文件路径或远端链接>`，并预告下一步。
5. 播报时直接贴出本步**将要执行的具体命令**（把 `$PROJECT`、`$COMP`、`$SKILL_DIR`
   换成实际值）。`references/` 下的文件是给 Agent 读的细节，不要让用户去打开文件。
6. 会改动远端的命令（`competitions create`、`settings update`、`pages`、`data update`、
   `solution create`、`launch`）先贴命令，等用户确认后再执行。
7. 需要用户去网页操作的步骤，**先给出可点击的链接**（竞赛页面
   `https://www.kaggle.com/c/<slug>`），再贴清单；不要只说“去网页设置”。

| 步骤 | 名称 | 需要你做 | 产出 |
|---|---|---|---|
| 1/7 | 最小信息确认 | 提供竞赛标题 | 标题 + 生成的 slug（本步不创建文件） |
| 2/7 | 生成模板与填充清单 | 按清单填 `competition.yaml` 与模板文件 | `$PROJECT` 完整目录与模板 |
| 3/7 | 准备数据并校验 | 放入公开数据与私有 Solution | `reports/data-manifest.json` |
| 4/7 | 本地同步与基线 | 可选提供自定义基线 | `host/`、`notebooks/baseline/`、`reports/baseline-manifest.json` |
| 5/7 | 创建远端竞赛并上传 | 确认执行远端命令 | 未上线远端竞赛、页面、公开数据 |
| 6/7 | 网页人工检查点与 Solution | 在网页完成指标与设置 | 竞赛可提交、评分器就绪 |
| 7/7 | Sandbox 验证与上线 | 当场确认上线 | CSV Sandbox 分数、Launch |

## 处理不明确的请求

不要在 prompt 里追问一堆配置。原则是**只有无法后补的才问，其余全部落到文件**：

| 类型 | 例子 | 处理 |
|---|---|---|
| 只在 prompt 里确认（无法后补） | 竞赛标题 | 标题由用户提供；slug 由我根据标题生成并展示，用户可改 |
| 写进文件，不在 prompt 里问 | 简介、截止时间、主持人用户名、指标、列名、文件名、团队人数、提交次数、加入方式、许可证 | 步骤 2 生成模板后，给出“文件 → 要填什么 → 示例”的填充清单 |
| 不替用户编造 | 课题背景、数据说明、规则条文 | 只给模板和示例，不预填业务事实；由用户确认后定稿 |

配套规则：

- prompt 里已经能读出的信息（主题、简介、截止时间、用户名等）可以在初始化时一并带上，但仍然要在填充清单里列出对应文件位置供核对。
- 先骨架后内容：模板先生成，数据后补；明确告知从步骤 3 起需要数据才能继续。
- 信息不足时绝不创建远端竞赛；Launch 仍需步骤 7 的当场确认。

## 遵守边界

- 只操作当前项目中的竞赛目录；项目外材料先复制到当前工作区。
- 使用 `uv run` 执行 Python 与 Kaggle CLI，不要求用户分享 Token。初始化会生成带依赖的 `pyproject.toml`（`kaggle>=2.2.6`、pandas、numpy、scikit-learn、PyYAML、pyarrow），先进入 `$PROJECT` 执行 `uv sync`。除 `init_competition.py` 外，所有 `uv run` 命令都必须在 `$PROJECT` 目录内执行。初始化脚本会自举：当前目录没有 `pyproject.toml` 时自动用 `uv run --with pyyaml` 重新执行，不需要事先安装依赖。
- 默认只初始化或校验；用户明确要求创建远端竞赛后才执行 `competitions create`。
- 把 Launch 视为独立、不可撤销动作。必须在所有检查通过后，得到用户当场明确“确认上线”才执行；此前的一般性授权不算上线确认。
- 只从 `data/public/` 上传公开数据，只从 `data/private/` 上传 Solution。发现答案、私有元数据或未声明文件时停止。
- 不声称网页专属设置已由 CLI 完成；在人工检查点暂停并等待用户确认。
- 默认开启 Notebooks 并关闭 Code Competition：参与者可以直接上传 CSV 提交，也可以使用基线 Notebook 的 Copy & Edit；不要要求普通参赛者通过 Notebook 版本提交。基线在 Launch 之前保持私有，Launch 之后再公开。
- 以多文件表格二分类和 Matthews Corrcoef 为完整自动化基线。其他官方指标可配置，但必须相应调整 Sandbox 期望值并实际验证，不能套用 MCC 结论。
- 静态资源可以纳入公开清单和校验；非表格基线必须由用户或当前任务补充数据适配与模型代码，并实际运行成功。
- 不包含普通参赛者账号的邀请、Rules、提交和上榜验收；只准备基线，并在 Launch 后尽量公开供参与者复制。

## 识别竞赛目录

将每场竞赛根目录记为 `$PROJECT`，将本 Skill 目录记为 `$SKILL_DIR`。标准目录为：

```text
$PROJECT/
├── competition.yaml
├── prepare_data.py             # 可选
├── data/{source,public,private}/
├── metadata/{abstract,overview,evaluation,data,rules}.md
├── host/                       # CLI 创建与页面配置
├── notebooks/baseline/
└── reports/{data-manifest.json,verification.json,...}
```

优先读取 `$PROJECT/competition.yaml`。缺少目录或配置时，**必须用 `init_competition.py` 初始化**，不要手工创建目录或复制 `competition.yaml`。

## 步骤 1/7：最小信息确认

**这一步做什么**：只确认一件事——竞赛的中文标题；我据此生成 slug（Kaggle 网址里用的
那一段英文）。不创建任何文件，也不会碰 Kaggle。
**完成后你会得到**：确认好的标题与 slug，可以开始建目录。

本步只向用户要一件无法后补的事：**竞赛中文标题**。除此之外不要在
prompt 里追问简介、截止时间、用户名、指标、列名、文件名等——它们都在步骤 2 的
填充清单里。

根据标题生成 slug 并展示给用户：

- 主体：标题是纯 ASCII 时转小写、非字母数字压成单个连字符、去掉首尾连字符；标题含中文
  时用 2–4 个英文词表达主题（可用领域常见英文术语），再转成小写 kebab-case；
- 后缀（避免与已有竞赛重名）：UTC 日期 `YYYYMMDD` 加 5 位随机小写字母，用单连字符连接，
  例如 `blade-icing-20261231-kqwtz`；
- 必须匹配 `^[a-z0-9]+(?:-[a-z0-9]+)*$`，整体不超过 40 个字符（主体尽量不超过 25）。

输出“标题 = …，slug = …（由我生成，可修改；后缀是日期加随机字母，避免重名）”和 7 步预告，
用户确认后进入步骤 2。
slug 会写进 `competition.yaml` 的 `competition.slug` 与 `baseline.notebook_slug`；
在步骤 5 创建远端竞赛之前都可以改，改完要同步 `baseline.notebook_slug`（保持
`notebook_title` 规范化后与它相等）并重跑 `sync_project.py`、`prepare_baseline.py`。

## 步骤 2/7：生成模板与填充清单

**这一步做什么**：在当前目录下创建竞赛目录，生成配置文件、5 个中文页面模板和数据字典
模板。绝大部分配置已按课堂默认值填好，只留下少量 `【请填写：…】` 位置。
**完成后你会得到**：一个待填写的目录（`competition.yaml`、`metadata/*.md`、
`data/public/data_dictionary.md`），以及我给出的逐文件填充清单。

在当前工作目录下创建竞赛目录：`$PROJECT` = `<当前目录>/<slug>`，目录名用步骤 1 生成的
slug。之后所有命令都在 `$PROJECT` 里执行。我会用下面的命令创建目录（你之前给过的
简介、截止时间、用户名我也会一并带上）：

```bash
uv run python "$SKILL_DIR/scripts/init_competition.py" \
  --target "$PROJECT" \
  --title "竞赛中文名称" \
  --slug "步骤 1 生成的 slug"
```

> Agent 注意（不要贴给用户）：`--brief`、`--deadline`、`--kaggle-username` 已知时一并
> 传入。初始化不依赖预装环境，缺 PyYAML 时脚本会用 `uv run --with pyyaml` 重新执行；
> 会创建完整目录（含 `data/source`、`data/private` 的 `.gitkeep`）；重复初始化同一目录
> 会被拒绝，已有的 `pyproject.toml` 沿用不覆盖。

然后**逐条给出填充清单**，明确“哪个文件、填什么、示例、不填会被哪个检查拦下”，
等用户填完再继续。模板里**需要你填写的位置一律用 `【请填写：…】` 标出**，其余文字
都是要直接发布的页面内容——把标记整段替换成你的内容，模板中不保留任何面向主持人的
说明（那会随页面公开）。公开文件里不得写入隐藏答案或 Public／Private 标签划分。

| 文件 / 位置 | 要填什么 | 示例 | 不填会怎样 |
|---|---|---|---|
| `competition.yaml` → `competition.brief_description` | 一句话简介 | `课堂练习：根据公开数据预测二分类标签` | `--stage draft` 报 needs a finalized value |
| `competition.yaml` → `competition.deadline` | 显式 UTC 截止时间 | `2027-01-05T15:59:00Z` | 同上；无时区或非 UTC 直接报错 |
| `competition.yaml` → `competition.kaggle_username` | 主持人 Kaggle 用户名 | `your_kaggle_user` | 同上；`prepare_baseline.py` 也会报错 |
| `competition.yaml` → `competition.metric.display_name` / `local_check` | 网页要选的官方指标名与内部键（默认 MCC） | `Matthews Corrcoef` / `mcc` | `local_check` 拼错直接报错；`display_name` 与网页不一致由步骤 6 人工核对 |
| `competition.yaml` → `data.id_column` / `data.target_column` | 实际列名（默认 `id` / `target`） | `id` / `label` | `validate_data.py` 报缺列并打印实际列名 |
| `competition.yaml` → `data.train` / `data.test` / `data.sample_submission` / `data.solution` 与 `data.public_files` | 实际文件名（train/test 可写成列表） | `train_a.csv` | `validate_data.py` 报文件缺失或“未声明文件” |
| `metadata/abstract.md`、`metadata/overview.md` | 把 `【请填写：一句话简介】` 换成真实简介；`overview.md` 的四处 `【请填写：…】` | — | `--stage draft` 报占位符 |
| `metadata/evaluation.md`、`metadata/data.md` | 各自的 `【请填写：…】` | — | 同上 |
| `metadata/rules.md` | 默认已可用，按课程需要改 | — | — |
| `data/public/data_dictionary.md` | 两处 `【请填写：…】` | — | `--stage draft` 给 warning |
| 数据文件 | `data/public/*` 与 `data/private/solution.csv` | — | 步骤 3 校验报错 |

默认值（不填就按这个，需要改直接改 `competition.yaml`）：团队人数 2、每日提交 2、
最终提交 1、Who Can Join `link`、Dataset License `CC0`、privacy `PRIVATE`、基线用
生成模板且 `visibility: private`、指标 MCC（`perfect_score: 1.0`、
`zero_score: 0.0`）。

改列名或文件名后，记得把 `metadata/overview.md`、`metadata/evaluation.md`、
`metadata/data.md`、`data/public/data_dictionary.md` 里出现的名字一起改掉。

> Agent 注意（不要贴给用户）：`--stage draft` 会自动检查 `data.md` 与数据字典是否提到
> 声明的文件名与列名，其余页面需要人工核对；`local_check` 必须命中
> [references/design-conventions.md](references/design-conventions.md) 的白名单；官方指标
> 只能在网页选择，CLI 无法设置。

## 步骤 3/7：准备数据并校验

**这一步做什么**：你把公开数据和私有答案放进目录，我跑一遍校验——列名、ID、标签、
提交格式是否对得上，公开目录里有没有混进答案或未声明文件。
**完成后你会得到**：`reports/data-manifest.json`（数据清单与指纹），以及
`data/private/` 里三个用于验证评分器的 CSV（完美、全零、随机）。

请用户把公开数据放入 `data/public/`、把 `solution.csv` 放入 `data/private/`；或提供 `data/source/` 与可选 `prepare_data.py`。

由 Agent 按 [references/prepare-data-review.md](references/prepare-data-review.md)
审阅 `prepare_data.py`（来源可信、只读写本竞赛目录、不输出 Token），把审阅结论贴给
用户后再运行：

```bash
uv run python "$SKILL_DIR/scripts/run_prepare_data.py" \
  --project "$PROJECT" \
  --confirm-reviewed \
  --source-note "数据来源与版本说明" \
  --timeout 300
```

然后校验：

```bash
uv run python "$SKILL_DIR/scripts/validate_data.py" --project "$PROJECT"
```

确认结果为 `0 error(s)`，并检查 `reports/data-manifest.json`。该脚本会：

- 校验配置、显式公开清单、路径与敏感文件；
- 校验表格 schema、ID、标签、可选 Usage、训练／测试特征和提交格式；Solution 可以包含 `id,target,Usage` 三列，也可以省略 `Usage` 让 Kaggle 自动采样 Public／Private；
- 对辅助公开文件做关键词扫描并提示人工确认；
- 生成 Public／Private 文件哈希与确定性数据指纹；
- 在私有目录生成完美、全零和固定随机 Sandbox 提交。

多份训练／测试文件时，在 `competition.yaml` 里用列表声明角色（例如
`data.train: [train_a.csv, train_b.csv]`），并把每个文件名补进 `metadata/data.md` 与
`data/public/data_dictionary.md`。生成的基线只读取单份 train/test，多文件时告诉我，我
改用自定义基线。

有错误时停止。修改数据后重新运行，不复用旧指纹。

> Agent 注意（不要贴给用户）：多文件时 `check_ready.py --stage draft` 会校验 `data.md`
> 与数据字典是否提到声明的文件名；生成基线需改 `baseline.mode: custom` 并在
> `load_data()` 中自行合并。

## 步骤 4/7：本地同步与基线

**这一步做什么**：把配置和页面同步成上传用的主机文件，生成一份基线 Notebook（读数据、
训练、预测、写出提交文件），并在本地跑通一遍。
**完成后你会得到**：`host/` 下可直接上传的页面与设置文件，`notebooks/baseline/` 下的
基线 Notebook，以及本地跑出的 `output/submission.csv`。

```bash
uv run python "$SKILL_DIR/scripts/sync_project.py" --project "$PROJECT"
uv run python "$SKILL_DIR/scripts/prepare_baseline.py" --project "$PROJECT"
uv run python "$PROJECT/notebooks/baseline/baseline.py"
uv run python "$SKILL_DIR/scripts/check_submission.py" \
  --project "$PROJECT" \
  --submission "$PROJECT/notebooks/baseline/output/submission.csv" \
  --score
uv run python "$SKILL_DIR/scripts/check_ready.py" --project "$PROJECT" --stage local
```

基线默认保持私有（上线前公开会被 Kaggle 拒绝）；我会检查它没有引用私有路径、答案文件
或 Token。本步只要求本地跑通，云端运行与公开可见性是上线之后的事。

> Agent 注意（不要贴给用户）：`baseline.visibility` 默认 `private`，因为未上线的私有
> 竞赛下公开 Notebook 绑定 `competition_sources` 会返回 `403 SaveKernel`。
> `prepare_baseline.py` 生成只含 `baseline.ipynb` 与 `kernel-metadata.json` 的
> `notebooks/baseline/push/` staging 目录，`check_ready.py --stage local` 会校验该目录
> 的文件集合并扫描私有标记。自定义 Notebook 放在同一目录，仍须生成正确的
> `kernel-metadata.json` 并绑定当前竞赛与数据指纹。云端运行与公开可见性记录在
> `verification.json` 的 `post_launch_checks`。

## 步骤 5/7：创建远端竞赛并上传

**这一步做什么**：在 Kaggle 上创建一场**未上线**的竞赛（只有你能看到，学生看不到、不能
提交），把中文页面和公开数据传上去，再回读确认远端与本地一致。
**完成后你会得到**：竞赛页面 `https://www.kaggle.com/c/<slug>`，中文页面和公开数据都已
就位；此时还不能提交，也还不能邀请学生。

本步会改动远端：先把下面的命令贴给用户，得到确认后再执行。`$COMP` 是
`competition.yaml` 的 `competition.slug`。

```bash
# 1) slug 预检：远端已有同名竞赛就停下，不要重复创建
uv run kaggle competitions settings get "$COMP" --json

# 2) 创建未上线竞赛
uv run kaggle competitions create -p "$PROJECT/host"

# 3) 更新简介与截止时间
uv run kaggle competitions settings update "$COMP" -f "$PROJECT/host/settings.json" --json

# 4) 上传中文页面：远端已有则更新，没有则创建
uv run python "$SKILL_DIR/scripts/sync_pages.py" --project "$PROJECT"

# 5) 公开数据（整目录替换）并回读远端文件列表
uv run kaggle competitions data update "$COMP" -p "$PROJECT/data/public" -m "更新公开竞赛数据"
uv run kaggle competitions files "$COMP" --page-size 100

# 6) 只读回读校验
uv run python "$SKILL_DIR/scripts/check_remote.py" --project "$PROJECT" --stage draft
```

页面会按远端已有的名称更新（Kaggle 可能保留 `Description` 这种大小写），不会重复创建。

若预检发现远端已有同名竞赛，我会停下来让你决定是复用检查还是换 slug。上传后我会回读
远端文件，确认没有答案或多余文件。

> Agent 注意（不要贴给用户）：本地页面名使用小写 `abstract`、`description`、
> `evaluation`、`data-description`、`rules`；`sync_pages.py` 按远端实际名称 update，
> 大小写差异只给 warning。换 slug 时要同时改 `competition.yaml` 的
> `competition.slug` 与 `baseline.notebook_slug`，并重跑 `sync_project.py`、
> `prepare_baseline.py`。`check_remote.py --stage draft` 有 error 时先修复，不要继续。

## 步骤 6/7：网页人工检查点与 Solution

**这一步做什么**：有些设置 CLI 改不了（评分指标、Rules、是否开启 Notebooks、提交次数、
团队人数、加入方式、许可证），需要你在网页上点一遍；确认后我上传私有答案文件，让
Kaggle 把评分器准备好。
**完成后你会得到**：竞赛在网页上处于可提交状态、评分器就绪（`Ready: true`），
`verification.json` 里记录了你确认过的网页设置。

把下面的清单**直接贴给用户**（把期望值换成 `competition.yaml` 里的实际值），等用户完成
并明确回复后再继续。清单前面先给出竞赛链接，让用户直接点开：

- 竞赛页面：`https://www.kaggle.com/c/<slug>`（未上线时只有你的账号能打开）。

需要你在网页确认的事项：

- 评分指标：在 Host／Settings → Evaluation Metric 选择 `<metric.display_name>`；
- 打开 Rules（Require Rules Agreement）；
- 打开 Notebooks（Enable Notebooks）；
- 关闭 Code Competition，并确认提交页面有 CSV 上传入口；
- 打开 Submissions；
- Daily Submissions = `<daily_submissions>`，Final Submissions = `<final_submissions>`，
  Maximum Team Size = `<max_team_size>`；
- Who Can Join = `<who_can_join>`，Dataset License = `<dataset_license>`；
- 所有页面已发布，Launch Checklist 全部通过。

确认后告诉我，我会上传私有答案文件并核对评分器状态。

> Agent 注意（不要贴给用户）：这些字段 `settings update` 可能返回 403，`settings get
> --json` 也可能省略，省略不代表 false，所以必须以用户网页确认为准；完整清单见
> [references/web-checklist.md](references/web-checklist.md)。按实际观察写入
> `verification.json` 的 `manual_web_confirmed`（含 `web_settings`），不要预填成功。
> `<slug>` 取自 `competition.yaml` 的 `competition.slug`；CLI 的 `competitions list
> --format json` 不返回链接字段，按 slug 拼出即可。

指标确认后上传 Solution（先贴命令，得到确认后执行）：

```bash
uv run kaggle competitions solution status "$COMP" --json
uv run kaggle competitions solution create "$COMP" -p "$PROJECT/data/private/solution.csv"
uv run kaggle competitions solution status "$COMP"
```

我会等到评分器 `Ready: true`、ID 列和 Public／Private 行数都正确，再进入下一步。

## 步骤 7/7：Sandbox 验证与上线

**这一步做什么**：用三个 CSV 提交（完美、全零、随机）验证评分器给分是否符合预期，然后
跑上线门禁；全部通过后请你当场确认，确认后才真正上线。
**完成后你会得到**：已上线的竞赛，学生可以通过邀请链接访问和提交；Launch 后我会立刻
回读，确认截止时间没有被改写。

1. 确认 Solution `Ready: true`。
2. 提交三个 CSV Sandbox（先贴命令，得到确认后执行），我会把实际分数记下来：

```bash
uv run kaggle competitions submit "$COMP" -f "$PROJECT/data/private/perfect_submission.csv" -m "Sandbox：完美提交" --sandbox --wait 600
uv run kaggle competitions submit "$COMP" -f "$PROJECT/data/private/zero_submission.csv" -m "Sandbox：全零提交" --sandbox --wait 600
uv run kaggle competitions submit "$COMP" -f "$PROJECT/data/private/random_submission.csv" -m "Sandbox：随机提交" --sandbox --wait 600
```

MCC 下完美提交应为 `1.00000`、全零提交应为 `0.00000`；其他指标使用经用户确认的预期。
3. 执行上线门禁：

```bash
uv run python "$SKILL_DIR/scripts/check_ready.py" \
  --project "$PROJECT" \
  --stage launch
```

4. 门禁全部通过后，我会把竞赛 slug、截止时间、公开文件数、评分验证结果和基线状态单独
   列给你，等你回复“确认上线”再执行：

```bash
uv run kaggle competitions launch "<COMP>"
```

5. Launch 后立即回读，确认截止时间没有被改写：

```bash
uv run kaggle competitions settings get "$COMP" --json
uv run kaggle competitions solution status "$COMP"
uv run kaggle competitions files "$COMP" --page-size 100
```

若截止时间改变，我会暂停后续邀请并报告。上线后把竞赛链接 `https://www.kaggle.com/c/<slug>`
给你；邀请链接要在网页 Launch Checklist 里复制，普通 URL 学生打不开。之后我会把基线公开
并验收 Copy & Edit 入口。

> Agent 注意（不要贴给用户）：`check_ready.py --stage launch` 会自己执行一次只读远端回读
> （写入 `reports/remote-readback.json`），比对标题、简介、截止时间、页面是否存在（大小写
> 不敏感）、公开文件名和 Solution 是否 ready；API 未返回的布尔设置不参与比较，只给
> warning；基线云端运行与公开可见性属于 `post_launch_checks`，不阻塞 Launch；任何 error
> 都停止。不要把主持人的 Sandbox 结果描述成普通参赛者上榜。基线公开若仍返回
> `403 SaveKernel`，改用不带 `competition_sources` 的公开 Notebook 并在页面或 Discussion
> 中链接，验收清单见 [references/web-checklist.md](references/web-checklist.md)。

## 使用资源

以下文件是给 Agent 读的细节；向用户播报时直接输出命令与清单，不要让用户去打开文件。

- 需要精确 CLI 顺序时读取 [references/host-workflow.md](references/host-workflow.md)。
- 需要人工设置或交付验收时读取 [references/web-checklist.md](references/web-checklist.md)。
- 遇到错误时读取 [references/troubleshooting.md](references/troubleshooting.md)。
- 指标与报告字段约定见 [references/design-conventions.md](references/design-conventions.md)。
- 初始化模板位于 `assets/`；不要直接修改模板来适配某一场竞赛，应修改该竞赛自己的 `$PROJECT`。
