# 网页人工检查清单

CLI 回执不能代替这些网页检查。以 `competition.yaml` 为目标值，把结果写入
`reports/verification.json` 的 `manual_web_confirmed`：既包括下面的 `web_settings`
人工字段，也包括 `pages_published`、`deadline_verified`、`launch_checklist_passed`
和 Sandbox 分数。

`settings update` 对多个布尔字段返回 403，`settings get --json` 也可能省略它们；
**被省略不代表 false**，因此这些字段一律在网页确认。`who_can_join` 使用 `link`、
`anyone` 或 `email_list`，`dataset_license` 使用 `CC0` 等短标识，不直接抄写网页长文案。

## 评分与答案

- [ ] Host／Settings → Evaluation Metric 选择配置中的 Kaggle 官方指标，并与 `competition.metric.display_name` 一致。
- [ ] 指标提供者为 Kaggle，不使用文字说明代替评分器配置。
- [ ] Solution 上传前状态显示 `Kernels metric: true`。
- [ ] Solution 最终 `Ready: true`，ID 列和 Public／Private 行数正确。

## General 与提交（全部网页确认）

- [ ] Require Rules Agreement／Rules Required 与配置一致，写入 `web_settings.rules_required`。
- [ ] Enable Notebooks 开启，写入 `web_settings.notebooks_enabled`。
- [ ] Code Competition 关闭，写入 `web_settings.code_competition`；普通参与者必须能直接上传 CSV 提交。
- [ ] Submissions 与配置一致，写入 `web_settings.submissions_enabled`，且确认提交页面存在 CSV 上传入口。
- [ ] Daily Submissions 等于配置值，默认 2。
- [ ] Final Submissions 等于配置值，默认 1。
- [ ] Maximum Team Size 等于配置值，默认 2。

## 访问与许可

- [ ] Who Can Join 为 Only people with a link，或配置明确指定的其他方式。
- [ ] Dataset License 为配置值，默认 CC0: Public Domain。
- [ ] 不通过改成 Public 或添加参赛者为 Host 来绕过邀请问题。

## 中文页面与 Launch Checklist

- [ ] `abstract`、`description`、`evaluation`、`data-description`、`rules` 均已更新并发布；远端保留 `Description` 等大小写名称不算问题。
- [ ] `description` 含 Overview、中文任务说明和 CSV 提交说明。
- [ ] 实际截止时间与配置一致，时区明确。
- [ ] Launch Checklist 全部通过。

## 基线 Notebook（Launch 后验收，记录在 `post_launch_checks`）

Launch 之前只要求基线在本地跑通；以下各项不阻塞上线：

- [ ] 基线已在主持人账号完整运行，状态为 COMPLETE。
- [ ] 输出包含有效的 `submission.csv`。
- [ ] 基线 Notebook 已改为公开（`is_private: "false"`）并关联当前竞赛。
- [ ] 基线对竞赛参与者可见，可在竞赛页面或 Overview 链接中打开。
- [ ] 参与者入口显示 Copy & Edit，可以创建自己的代码版本。
- [ ] Notebook 中不包含隐藏答案、私有路径、Token 或主持人私有文件。
- [ ] 如需验证评分器，CSV Sandbox 已完成评分并可记录 `baseline_csv_sandbox_score`。

若公开绑定竞赛仍返回 `403 SaveKernel`，改用不带 `competition_sources` 的公开
Notebook，并在竞赛页面或 Discussion 中链接。

参与者可以使用公开基线 Copy & Edit，也可以完全在本地训练后直接上传 CSV；
不需要提交 Notebook 版本作为正式参赛提交。

普通参赛者实际接受 Rules、提交和上榜属于独立验收，不在本 Skill 的自动完成范围内。
