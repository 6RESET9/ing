# 运行产物说明

运行产物统一写入工作目录下的 `.run_artifacts/`。旧版本生成的下划线文件名仍可被读取和迁移，新运行优先使用下面的文件名。

旧缓存别名 `issues_output.json`、`consistency_decisions_output.json`、`fixes_output.json`、`remaining_issues_output.json` 不再由新运行写出；如果同目录已有对应的规范文件，新运行开始时会删除这些旧别名。

## 主要 JSON

### `review_results.json`

阶段一的术语审查结果。阶段二自动修正后，这个文件也是后续写出 Excel 使用的审查结果。

### `review_results_retry.json`

仅在失败条目补跑时使用，保存补跑后的审查结果。

### `consistency_issues.json`

本地规则在自动修正前检查出的候选一致性问题。它只表示“需要进一步判断”，不表示一定要修改。

### `consistency_decisions.json`

一致性 AI 对每个 pair 的判断记录。每项包含 `short_term`、`long_term`、`decision`、`reason` 和可选 `fixes`。

### `auto_fixes.json`

实际会自动应用的修正。只有通过安全检查的 `fix` 才会写入这里；`manual`、冲突项、修正后仍不一致的项不会写入。

### `remaining_consistency_issues.json`

自动修正后，本地规则再次检查出的剩余候选问题。该文件保留原始复查证据，便于排查。

### `manual_review_items.json`

人工处理清单。它会合并：

- 一致性 AI 明确判为 `manual` 的 pair
- 一致性 AI 给出修正但未通过自动应用检查的 pair
- `remaining_consistency_issues.json` 中自动修正后仍存在、且没有被一致性 AI 判为 `no_change` 的 pair

合并时按 `short_term + long_term` 去重。每项会尽量写清楚未自动处理的具体原因，例如短译文和长译文的标点差异。

## Excel

### `glossary_output.xlsx`

最终术语表。

### `modified.xlsx`

修改记录。

人工审查弹窗可按需导出 `manual_review_items.xlsx`，该文件不默认生成。
