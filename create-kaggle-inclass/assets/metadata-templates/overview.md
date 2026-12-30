# {{title}}

## Overview

{{brief}}

【请填写：课题背景、研究目标和实际应用意义，2–4 句即可。】

## Description

### 竞赛任务

根据训练数据构建二分类模型，并预测测试集中每条记录的 `{{target_column}}` 标签。

【请填写：补充任务细节，例如预测粒度、评价重点、已知难点。】

### 数据与提交

- 公开数据：`{{train_file}}`、`{{test_file}}`、`{{sample_file}}`，字段说明见 `data_dictionary.md`。
- 提交文件：列名为 `{{id_column}},{{target_column}}`，行数与 ID 与 `{{sample_file}}` 一致。

【请填写：补充数据来源、许可、缺失值约定或辅助资源读取方式。】

### 参与方式

本竞赛已开启 Kaggle Notebooks，但不强制使用 Notebook 提交；你可以直接上传 CSV 结果。

1. 接受竞赛规则并阅读数据说明。
2. 下载公开数据，在本地或其他环境训练后上传 `{{sample_file}}` 格式的 CSV。
3. 如果竞赛 Notebooks 页面提供基线 Notebook，可以点击 **Copy & Edit** 创建自己的版本。
4. 在 Kaggle Notebook 中选择 **Save Version → Save & Run All** 完整运行，或在自己环境运行。
5. 导出提交文件，在竞赛提交页面直接上传 CSV。
6. 在 **My Submissions** 查看评分结果。

## Evaluation

本竞赛使用 Kaggle 官方指标 **{{metric_display_name}}**。

【请填写：用 1–2 句说明该指标的含义与取值方向；完整评分规则见「评分方式」页面。】

基线仅用于演示数据读取、训练、预测和提交链路，不代表竞赛目标性能。
