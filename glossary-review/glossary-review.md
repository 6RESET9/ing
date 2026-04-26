---
name: glossary-review
description: "韩中术语表校对 - 脚本批量审查 + 主控一致性判断。当用户需要校对韩中翻译术语表、审查术语翻译质量、清理术语表中的无效条目时使用此 skill。适用于任何韩中翻译项目（小说、游戏、影视等）。即使用户只是说"校对术语"、"检查术语表"、"清理glossary"，也应触发此 skill。"
allowed-tools:
  - Bash
  - Read
  - Write
  - Edit
argument-hint: "[--limit N] 限制处理条数 | [--retry-failed] 只重跑上次失败的条目"
---

# 韩中术语表校对 Skill

你是术语校对主控。审查交给 `glossary_review.py` 脚本（自己调 API 并发审查），子串一致性检查交给 `glossary_helper.py check-consistency`（O(n²) 对比），你只做**判断哪些不一致需要修正**和**最终输出**。

## 流程概览

```
① Bash: glossary_review.py (脚本并发审查所有术语，必须带 background)
② Bash: glossary_review.py --retry-failed (仅在首轮有失败时执行一次)
③ Bash: glossary_helper.py check-consistency (脚本找出子串不一致)
④ Read: _consistency_issues.json (读取不一致列表)
⑤ 你判断: 哪些是真的不一致，哪些是合理差异，写修正脚本
⑥ Bash: glossary_helper.py write (写 Excel) + 清理
```

## 项目文件

| 文件 | 用途 |
|------|------|
| `output_detail.txt` | 术语 + 上下文源文件 |
| `output.xlsx` | 原始术语表 |
| `简介.txt` | 作品背景设定 |
| `cfg.json` | API 配置 (base_url, api_key, model, MAX_WORKERS, BATCH_SIZE) |
| `glossary_review.py` | AI 审查脚本（并发调 API，含重试） |
| `glossary_helper.py` | 数据处理脚本 |

## Phase 1: 脚本审查（1-2 次 Bash）

如果 `_review_results.json` 已存在且用户要求“开始一致性校对”，跳过 Phase 1，直接执行 Phase 2。

**正常模式**：
```bash
python glossary_review.py --config cfg.local.json --detail output_detail.txt --background 简介.txt --output _review_results.json [--limit N]
```

**重跑失败条目**（用户传了 `--retry-failed`）：
```bash
python glossary_review.py --config cfg.local.json --retry-failed _failed_entries.json --background 简介.txt --output _review_results.json --base-results _review_results.json
```

stdout 输出 JSON 摘要：`{"total": N, "reviewed": N, "failed": N, ...}`
若未传 `--base-results`，脚本会在发现 `--output` 已存在时自动按基底合并，避免覆盖首轮结果。

执行约束：

- 不要并发启动多个 `glossary_review.py` / `glossary_pipeline.py`。
- 不要把同一条审查命令重复放到后台执行。
- 如果看到“同类任务仍在运行”，等待当前进程结束后再继续。

## Phase 2: 一致性检查（2 次 Bash + 1 次 Read）

### Step 1: 脚本检查子串一致性

```bash
python glossary_helper.py check-consistency --input _review_results.json --output _consistency_issues.json
```

脚本自动完成 O(n²) 对比，输出不一致列表。stdout 输出：`{"active_terms": N, "issues_found": N}`

### Step 2: 读取不一致列表

用 Read 读取 `_consistency_issues.json`。每条格式：
```json
{
  "short_term": "경희",
  "short_translation": "景熙",
  "short_is_character": true,
  "long_term": "주경희",
  "long_translation": "周敬熙",
  "long_is_character": true,
  "problem": "'景熙' 不是 '周敬熙' 的子串"
}
```

### Step 3: 你判断哪些需要修正

这是你的核心价值。不一致分两种：

**需要修正**（翻译确实不统一）：
- 人名子串：경희(景熙) vs 주경희(周**敬**熙) → 应改为 周**景**熙
- 专有名词：호완 병원(浩琓医院) vs 잠실 호완 병원(蚕室**好缓**医院) → 应改为 蚕室**浩琓**医院

**合理差异**（不需要修正）：
- 通用词在复合词中合理简化：귀신(鬼魂) vs 개 귀신(犬鬼) — "犬鬼"不需要包含"鬼魂"
- 概念词在专有名词中合理变形：무당(巫师) vs 큰무당(大巫) — "大巫"不需要包含"巫师"
- 地理通名的意译简化：오름(山岳) vs XX오름(XX岳) — "岳"是"山岳"的简化，合理

**判断原则**：
- `is_character: true` 的人名对 → 大概率需要修正
- 短术语是通用词（鬼、巫师、山岳）而长术语是专有名词 → 大概率合理差异
- 同一组织/地名的长短版本 → 需要修正

### Step 4: 执行修正

将需要修正的条目写成 `_fixes.json`，然后用 `apply-fixes` 命令应用：

```json
{
  "korean_term": ["新翻译", "修正原因"],
  "주경희": ["周景熙", "与 경희(景熙) 统一"]
}
```

```bash
python glossary_helper.py apply-fixes --input _review_results.json --fixes _fixes.json && rm -f _fixes.json
```

脚本会修改 `recommended_translation`、将 `judgment_emoji` 改为 `⚠️`、在 `justification` 中追加修正原因。

## Phase 3: 输出（1 次 Bash）

**正常模式**：
```bash
python glossary_helper.py write --input _review_results.json --output glossary_output.xlsx --log modified.xlsx --original output.xlsx && rm -f _review_results.json _consistency_issues.json _consistency_data.json
```

**重跑模式**（`--retry-failed`）：加 `--merge` 合并到现有输出/日志，不覆盖：
```bash
python glossary_helper.py write --input _review_results.json --output glossary_output.xlsx --log modified.xlsx --original output.xlsx --merge && rm -f _review_results.json _consistency_issues.json _consistency_data.json
```

如果有失败条目，`_failed_entries.json` **不清理**。

打印摘要：
```
| 指标 | 数量 |
|------|------|
| 总计 | N |
| ✅ 保留 | N |
| ⚠️ 修改 | N |
| 🗑️ 删除 | N |
| 一致性修正 | N |
| 失败条目 | N |
```

如果有失败条目：
```
⚠️ 有 N 条术语审查失败，已保存到 _failed_entries.json
运行 /glossary-review --retry-failed 可重新处理
```
