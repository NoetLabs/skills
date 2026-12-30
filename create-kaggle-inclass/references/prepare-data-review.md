# `prepare_data.py` 审阅与运行清单

`prepare_data.py` 是可选的数据构建脚本。运行前必须人工审阅并记录来源；不要执行来源不明或范围不受限的脚本。

## 运行前审阅

- [ ] 脚本来源可信，并记录来源说明（仓库、作者、版本或课程材料链接）。
- [ ] 脚本只读写当前 `$PROJECT` 下的 `data/source/`、`data/public/`、`data/private/`、
      `reports/` 等目录，不访问网络、不读写项目外路径、不读取或输出 Token。
- [ ] 脚本不会把 `solution.csv`、Sandbox 提交、验证报告或私有元数据写入
      `data/public/`。
- [ ] 脚本不会修改 `competition.yaml`、`metadata/`、`host/` 或基线 Notebook。
- [ ] 脚本依赖已在项目 `pyproject.toml` 中声明，并能通过 `uv run` 运行。
- [ ] 脚本输出可重复，或已记录必要的随机种子和输入版本。

## 受控运行

审阅通过后，使用受控运行器保存来源和执行记录：

```bash
uv run python "$SKILL_DIR/scripts/run_prepare_data.py" \
  --project "$PROJECT" \
  --confirm-reviewed \
  --source-note "课程数据包 v1，由课程组提供"
```

运行记录写入 `reports/prepare-data-run.json`，包括脚本哈希、来源说明、输入/输出目录、
起止时间、退出码和输出摘要。

## 运行后检查

- [ ] 运行记录的 `return_code` 为 `0`。
- [ ] 检查 `data/public/` 只包含计划公开的文件。
- [ ] 检查 `data/private/solution.csv` 存在且未出现在 `data/public/`。
- [ ] 重新执行 `validate_data.py`、`sync_project.py` 和 `prepare_baseline.py`，
      使数据指纹、基线绑定和报告保持一致。
