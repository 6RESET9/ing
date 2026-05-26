# PG Reviewer

韩中术语校对工具。项目提供两种使用方式：

- GUI：适合日常人工操作，支持开始新任务、停止、继续上次任务、失败条目补跑、一致性校对。
- CLI：适合手工拆步骤排查，或在没有 GUI 的场景下运行。

## 主要能力

- 使用 `review_api` 对术语表做批量 AI 审查
- API 调用失败时自动补试
- 第一轮批量审查结束后自动补跑失败条目
- 对审查结果做一致性检查，并调用 `consistency_api` 生成修正建议
- 人物类一致性候选支持“归一化后包含”判断，可识别省姓、常见助词附着等写法
- 将修正结果写回 Excel，同时输出修改日志
- 保存任务状态，支持中断后继续

## 目录说明

- `app.py`：GUI 入口
- `gui_tabs.py`：设置、提示词、校对、日志四个页面
- `gui_worker.py`：后台任务线程与继续任务逻辑
- `glossary_review.py`：批量审查与一致性修正建议
- `glossary_helper.py`：一致性检查、应用修正、写回 Excel
- `glossary_pipeline.py`：CLI 一键流程入口
- `cfg.local.json`：本地配置
- `build.spec` / `build.bat`：Windows 打包

## 运行环境

- Windows 10 / 11
- Python 3
- 可访问的 LLM 接口

依赖见 [requirements.txt](E:/怪谈上班/agent-check/requirements.txt)：

```powershell
PySide6>=6.5.0
pandas>=1.5.0
openpyxl>=3.0.0
xlsxwriter>=3.0.0
```

## 从源码直接运行

### 1. 安装依赖

```powershell
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
```

### 2. 配置 API

编辑 [cfg.local.json](E:/怪谈上班/agent-check/cfg.local.json)，至少填写这些字段：

- `review_api.api_key`
- `review_api.api_format`
- `review_api.base_url`
- `review_api.model`
- `consistency_api.api_key`
- `consistency_api.api_format`
- `consistency_api.base_url`
- `consistency_api.model`

如果你用环境变量存 API Key，也可以改：

- `review_api.api_key_env`
- `consistency_api.api_key_env`

### 3. 准备工作目录

GUI 和大部分 CLI 命令都依赖一个工作目录，目录内通常需要这些文件：

- `output_detail.txt`：待审查术语详情
- `output.xlsx`：原始 Excel
- `简介.txt`：作品背景简介

### 4. 启动 GUI

```powershell
python app.py
```

启动后：

1. 在“设置”页选择工作目录并填写 API 配置
2. 在“提示词”页检查简介、审查策略、一致性策略
3. 在“校对”页开始任务

## CLI 用法

### 一键流程

先生成建议项：

```powershell
python glossary_pipeline.py --config cfg.local.json
```

确认建议项后，应用修正并写回 Excel：

```powershell
python glossary_pipeline.py --config cfg.local.json --apply-fixes
```

### 手工拆步骤

批量审查：

```powershell
python glossary_review.py --config cfg.local.json --detail output_detail.txt --background 简介.txt --output _review_results.json
```

重跑失败条目：

```powershell
python glossary_review.py --config cfg.local.json --retry-failed _failed_entries.json --background 简介.txt --output _review_results.json --base-results _review_results.json
```

一致性候选检查：

```powershell
python glossary_helper.py check-consistency --input _review_results.json --output _consistency_issues.json
```

只做一致性阶段：

```powershell
python glossary_pipeline.py --config cfg.local.json --consistency-only
```

生成修正建议：

```powershell
python glossary_review.py suggest-fixes --config cfg.local.json --issues _consistency_issues.json --review-results _review_results.json --background 简介.txt --output fixes_template.json
```

应用修正：

```powershell
python glossary_helper.py apply-fixes --input _review_results.json --fixes fixes_template.json
```

写回 Excel：

```powershell
python glossary_helper.py write --input _review_results.json --output glossary_output.xlsx --log modified.xlsx --original output.xlsx
```

## 常见输出文件

- `_review_results.json`：批量审查结果，包含短上下文摘录 `context_excerpt`
- `_review_results_retry.json`：失败条目补跑后的结果
- `_failed_entries.json`：仍未成功的条目
- `_consistency_issues.json`：一致性候选问题
- `fixes_template.json`：一致性修正建议
- `glossary_output.xlsx`：最终输出
- `modified.xlsx`：修改日志

## 一致性说明

- 普通词条的一致性候选仍按原始韩文直接包含判断。
- 人物词条会额外做归一化比较：保留原词，同时尝试去掉常见助词，并按“全名 / 去姓短名”关系判断。
- 一致性阶段送给 `consistency_api` 的内容除了候选问题和作品简介，还会带上 `short_context / long_context` 两段局部上下文摘录，便于 LLM 判断是否真的需要统一。

## 打包为 exe

安装 `pyinstaller` 后可以执行：

```powershell
pyinstaller --noconfirm build.spec
```

或运行：

```powershell
build.bat
```

默认输出目录：

- `dist\PG Reviewer\`

## 补充说明

- GUI 的“继续上次任务”会继续使用当前保存的 API 配置。
- 继续任务前，GUI 会重写运行时简介文件，因此会带上你当前编辑框中的简介内容。
- 如果你希望整轮任务都统一使用新的模型、提示词或简介，建议开始新任务，不要继续旧任务。
