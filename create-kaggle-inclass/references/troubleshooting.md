# 故障处理

| 现象 | 原因 | 处理方式 |
|---|---|---|
| 初始化提示目标非空 | 防止覆盖已有竞赛材料 | 换用新目录，或人工盘点后再决定是否复用；不要强制覆盖 |
| `Invalid folder` | 旧流程中 `competitions init` 前目录不存在 | 使用 `init_competition.py` 创建完整目录；不要在不存在的路径手工 init |
| `Missing data directories` | 目录不是由 `init_competition.py` 创建，或空目录在 clone／`git clean` 后丢失 | 用 `init_competition.py --target <项目目录>` 重建；`data/source`、`data/private` 带 `.gitkeep`，不要手工创建目录 |
| `local_check must be one of` | `competition.metric.local_check` 拼写不在白名单 | 改成 `mcc`、`accuracy`、`auc`、`f1`、`logloss`、`rmse`、`mae` 或 `none`；对照表见 design-conventions.md |
| `Unlisted file would be uploaded publicly` | `data/public/` 存在未声明文件 | 审查文件；公开所需文件加入 `public_files`，其余移出公开目录 |
| 公共目录出现答案文件 | public/private 隔离被破坏 | 停止上传，检查构建脚本和公开清单；不要忽略告警 |
| `ID(s) appear in more than one file` | 同一角色的多个文件 ID 重复 | 去重或拆分文件；跨文件 ID 必须唯一 |
| `The generated baseline reads one train and one test file` | 声明了多份 train/test | 改用 `baseline.mode: custom` 并在 `load_data()` 中自行合并 |
| `does not mention [...]` | `metadata/data.md` 或数据字典与 `competition.yaml` 不一致 | 把声明的文件名与 `id_column`／`target_column` 补进这两个文件 |
| Parquet 读取失败 | 文件损坏或缺少读取引擎 | 使用项目 uv 环境并检查 PyArrow；重新生成可读取文件 |
| 基线提示数据指纹过期 | 数据在 manifest 或基线生成后发生变化 | 重新运行 `validate_data.py`、`prepare_baseline.py` 和本地基线 |
| `SaveKernel` 标题／ID 400 | Notebook 标题不能解析为指定英文 slug | 让 ASCII `notebook_title` 规范化后严格等于 `notebook_slug` |
| 页面创建冲突或更新找不到页面 | 未确认远端页面是否存在 | 运行 `sync_pages.py` 先 `pages list` 再 upsert；它按远端实际名称更新，不会创建大小写重复页 |
| 远端页面叫 `Description` 而不是 `description` | Kaggle 保留默认页面名称，重命名会返回 400/409 | 不重命名；`sync_pages.py` 与回读都按大小写不敏感匹配，差异只给 warning |
| Launch 的 Edit Overview Tab 不通过 | `abstract` 或其他页面未更新／发布 | 运行 `sync_pages.py --publish` 并确认 abstract、description、evaluation、data-description、rules 全部已发布 |
| Solution 上传成功但创建返回 400 | 尚未配置实际官方评分指标 | 先在网页选择指标并确认 `Kernels metric: true`，再上传 Solution |
| 页面写了指标但评分不工作 | Evaluation 文案不是评分器配置 | 在 Host → Evaluation Metric 选择并保存官方指标 |
| `settings update` 对布尔字段返回 403 | 账号或服务端限制（`rules_required`、`only_allow_kernel_submissions` 等） | `host/settings.json` 只保留 `briefDescription` 与 `deadline`；布尔设置在网页完成并写入 `verification.json` 的 `manual_web_confirmed.web_settings` |
| 回读提示字段未被 API 返回 | `settings get --json` 省略等于 proto 默认值的字段，省略不代表 false | 不要按 false 处理；在网页确认后写入 `manual_web_confirmed.web_settings`，回读只给 warning |
| `SaveKernel` 403 `You don't have access to this resource` | 原因不止未接受 Rules：竞赛尚未上线、竞赛为私有、公开 Notebook 绑定私有竞赛、Notebook 可见性限制或服务端策略 | Launch 前保持基线私有（`baseline.visibility: private`）；Launch 后再改公开；若仍 403，改推不带 `competition_sources` 的公开 Notebook 并在页面或 Discussion 链接；不要反复围绕 Rules 排查 |
| `data update` 后旧文件消失 | 命令整体替换公开文件集合 | 每次上传完整的 `data/public/`，随后比对远端清单 |
| Notebook 运行成功但没有提交文件 | 输出路径或运行版本错误 | 确认写入 `/kaggle/working/submission.csv`，检查实际成功版本输出 |
| Notebook 基线输出使用旧代码 | 固定假设版本号为 1（仅 Code Competition 场景需要按版本提交） | 标准课堂模式不要求 Notebook Sandbox；如未来启用 Code Competition，使用本次 `kernels push` 产生的实际成功版本号 |
| 私有竞赛普通 URL 找不到页面 | 普通 URL 不是专属邀请链接 | 主持人在 Launch Checklist 复制完整邀请链接；本 Skill 不执行参赛者验收 |
| hosted 列表搜索显示无结果 | 私有竞赛和搜索过滤组合产生误导 | 使用不带 slug 过滤的 `--group hosted`，再直接读取设置 |
| Launch 后日期变化 | 网页或上线流程可能改写设置 | Launch 后立即回读；若变化，暂停邀请并报告 |
| 新账号 commit 提示账号过新 | 账号级 Notebook 运行资格限制 | 检查账号验证并稍后再试；CLI 不是绕过方式，持续存在时联系 Kaggle Support |

## 不应继续的情况

- 数据校验存在任何 error。
- 公开文件清单未与远端一致。
- 完美提交评分不符合配置预期。
- 本地基线未跑通或输出无效；标准模式不要求 Notebook Sandbox，CSV Sandbox 评分未验证时不得宣称评分器已验证。
- 人工网页设置（`manual_web_confirmed.web_settings`）与 `competition.yaml` 不一致。
- `check_ready.py --stage launch` 存在任何 error。
- 用户没有当场明确确认上线。
