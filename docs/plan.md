# 韩中术语校对工具 — 桌面 GUI + EXE 打包计划

## Context

当前项目（`E:\怪谈上班\agent-check`）已实现完整的 CLI 术语校对管线：`glossary_review.py`（AI 批量审查）→ `glossary_core.py`（一致性检测）→ `glossary_helper.py`（数据处理/Excel 输出）→ `glossary_pipeline.py`（全流程编排）。为了让不会用 Python 脚本的朋友也能使用，需要加一层 GUI 并打包成 exe。

写 GUI 不算传统意义的"前端"（前端特指 Web），但属于**用户界面层**开发，概念类似。

---

## 框架选型：PySide6

| 维度 | tkinter | PySide6 |
|------|---------|---------|
| 安装 | Python 自带 | pip ~30MB |
| 打包体积 | 最小 15-25MB | 60-100MB（可优化到 70-90MB） |
| 后台线程通信 | queue + after() 轮询，易出 bug | **Signal/Slot 天然线程安全** |
| UI 能力 | 基本够用 | QTabWidget/QProgressBar/QTextBrowser/QSpinBox 原生全覆盖 |
| 许可证 | PSF | **LGPL（商用友好）** |

选 PySide6 的核心理由：本项目 `run_review()` 可能跑几十分钟不能阻塞 GUI，PySide6 的 `QThread + Signal` 是最优雅的后台任务方案。

---

## 工作流重构：4 Phase → 2 Stage（v2 方案）

### 重构原因

原 4 Phase 设计在 UI 层暴露了过多实现细节，用户需要理解 Phase 1-4 的含义并手动勾选组合，存在以下问题：

1. **"重跑失败条目"作为独立选项意义不大** — Phase 1 已内置自动重跑逻辑，且不一定有失败条目
2. **Phase 2（一致性提取）是纯代码 < 1 秒** — 用户无需感知，应自动串联到 Phase 3
3. **Phase 3+4（LLM 修正 + 应用输出）是一个用户动作** — 不需要拆开让用户分别勾选
4. **Phase 复选框组合校验复杂** — 存在非法组合（如只勾 Phase 4），增加了代码和用户认知负担

### 新的 2 Stage 模型

| | 阶段一：批量审查 | 阶段二：一致性校对 |
|---|---|---|
| **用户理解** | AI 审查所有术语 | 检测并修正不一致 |
| **内部步骤** | 逐批 LLM 审查 → 自动重跑失败条目 | 代码提取不一致 → LLM 修正建议 → 应用修正 → 输出 Excel |
| **涉及 API** | review_api | consistency_api |
| **耗时** | 长（几分钟到几十分钟） | 中等（几秒到几分钟） |
| **可独立运行** | 总是第一步 | 只要有审查结果就能跑 |

### 用户视角的操作流程

```
选择工作目录 → 点击"开始校对"
  ├─ 阶段一：批量审查（进度条，可中途停止）
  │   └─ 自动重跑失败条目（如有）
  │   └─ 结束后显示"审查完成，X条成功，Y条失败"
  │       └─ 若仍有失败：显示"重试失败条目"小按钮
  │
  ├─ 阶段二：一致性校对（自动开始，或用户手动点开始）
  │   ├─ [瞬间] 提取不一致术语
  │   ├─ [LLM] 生成修正建议
  │   ├─ [瞬间] 应用修正
  │   └─ [瞬间] 输出 Excel
  │
  └─ 完成：显示结果摘要 + 打开输出目录
```

### 对 gui_worker.py 的影响

- `_run_phase1()` + 自动重跑 = **Stage 1**
- `_run_phase2()` + `_run_phase3()` + `_run_phase4()` 合并 = **Stage 2**
- `validate_phase_options()` 简化（只需 2 个开关）
- `gui_run_state.py` 的 `phase_status` 从 4 个 key 简化为 2 个

---

## 界面布局：左侧栏 + 4 页面（v2 方案）

### 全局设计

#### 侧边栏优化
- **去重标题**：侧边栏顶部放大号 "韩中校对"（不再重复窗口标题），版本号 v1.0 移至侧边栏底部边缘
- **选中状态增强**：当前选中项加深背景色，未选中项图标颜色降低透明度变灰

#### 视觉留白与卡片阴影
- **卡片内边距增大**：contentsMargins 从 (20,16,20,16) 增至 (24,20,24,20)，呼吸感更强
- **阴影柔和化**：降低不透明度（rgba(0,0,0,20) → rgba(0,0,0,12)），增大模糊半径（blur 12→18），更接近 macOS / Fluent Design

#### 状态栏改为全宽底栏
- 去掉单独的 QStatusBar，将状态信息集成到校对页进度区内部显示，或用 Toast 浮动提示

---

### 页面 1: ⚙ 设置

#### 合并 API 配置
- 将"审查 API"和"一致性 API"合并为一张 **【大模型 API 配置】** 卡片
- 内部用紧凑的上下排布：先审查 API（3 行：Key/URL/Model），分隔线，再一致性 API（3 行）
- 每组 API 配置旁各放一个 **"测试"小按钮**，点击后旁边显示绿色 ✓ 或红色 ✗ 结果
- API Key 保留密码模式 + 显示/隐藏切换（现有方案好）

#### 并发控制
- 保持现有 QSpinBox 布局，不变

#### 工作目录 + 文件检测（从校对页迁入）
- **工作目录卡片**下方直接显示文件检测结果（从校对页的"输入文件"卡片迁移过来）
- 用户选择目录后**自动触发检测**，无需手动点击刷新
- 检测项：术语详情 `output_detail.txt`、原始 Excel `output.xlsx`、简介文件 `简介.txt`
- 每项显示：文件名 + 状态（绿色 "已找到" / 红色 "未找到"）+ 条目总数
- 保留"刷新检测"按钮，但改为小号次级按钮

#### 底部按钮固定
- "保存配置"和"重置"按钮悬浮固定在页面右下角（或卡片底部右侧），符合现代表单规范

---

### 页面 2: ✏ Prompt

#### 文本域优化
- 三个输入框（作品简介、审查策略、一致性策略）都改为**明显的多行文本域**（QPlainTextEdit）
- **去掉 maxHeight 限制**，允许用户拖拽右下角调整高度
- 作品简介给更大的初始高度（minHeight 150px+）

#### 辅助文字弱化
- 说明文字（"作品背景设定，会作为上下文…"等）改为灰蓝色 #8c98a4，字号缩小到 12px，拉开标题-说明-输入框的视觉层级

#### 文件操作按钮精简
- "从文件加载"和"保存到文件"改为小型图标按钮或放在输入框右上角作为悬浮小按钮

---

### 页面 3: ▶ 校对（核心操作页）

#### 步骤流水线取代复选框
- 去掉 Phase 1-4 复选框
- 改为 **Stepper 步骤条**可视化：

```
 ① 批量审查  ─────>  ② 一致性校对  ─────>  ✓ 完成
   [当前]              [等待]                [等待]
```

- 当前运行的步骤高亮（蓝色圆圈 + 粗体）
- 已完成的步骤显示 ✓（绿色）
- 等待的步骤显示灰色圆圈
- 用户可以选择从哪一步开始（点击步骤节点切换起始点）

#### 操作区整合
- **主按钮**："开始校对" / "停止" — 大号蓝色/红色 Primary Button
- **次级按钮**："继续上次任务" — 次级样式（灰底黑字）
- **折叠面板**："运行参数" 可展开/收起（⚙ 图标），内含：
  - 条目限制（下拉框：全部/5/10/20/50）
  - 其他高级选项（预留）
- "仅重跑失败条目" — 不再作为独立选项；阶段一完成后若有失败条目，在结果摘要区显示"重试失败条目"小按钮

#### 进度展示
- 进度条上方显示当前动作详情（如："正在处理: 批次 32/145 — 检查角色名称一致性..."）
- 保留已用时间计时器

#### 结果摘要
- 完成后显示统计信息 + 打开输出目录按钮
- 若阶段一完成后仍有失败条目，显示提示 + "重试失败条目"小按钮

---

### 页面 4: ☰ 日志

#### 工具栏整合
- 将"自动滚动"、"清空"、"导出日志"整合到日志文本区域**右上角**作为工具栏
- 改为小图标+文字形式，布局更紧凑

#### 日志字体与着色
- 日志文本使用等宽字体：Consolas / Fira Code
- `[INFO]` 标签着蓝色，`[WARN]` 着橙色，`[ERROR]` 着红色，前缀高亮

---

## 后端与 GUI 通信

```
GUI 主线程 (Qt 事件循环)           PipelineWorker (QThread)
   ↑                                    │
   ├── progress_updated (Signal) ◄──────┤ 调用 run_review / run_pipeline
   ├── log_message (Signal) ◄───────────┤ 通过 StderrRedirector 劫持日志
   ├── phase_changed (Signal) ◄─────────┤
   ├── task_finished (Signal) ◄─────────┤
   └── task_error (Signal) ◄────────────┘
```

- QThread 作为"不阻塞 GUI"的容器，内部仍使用现有 `ThreadPoolExecutor` 做 API 并发
- 日志劫持：`StderrRedirector` 捕获现有 `glossary_review.log()` 的 stderr 输出，解析 `[LEVEL]` 前缀后 emit Signal
- 取消机制：`threading.Event` 传入 `run_review`，在 `as_completed` 循环中检查

---

## 对现有代码的改造（最小侵入）

仅改 2 个文件，新增可选参数，CLI 完全向后兼容：

### `glossary_review.py`（已改）
- `run_review(args, progress_callback=None, cancel_event=None)`
- `suggest_consistency_fixes(..., progress_callback=None)`
- `extract_fix_suggestion_items()` 兼容多种 LLM 返回格式

### `glossary_pipeline.py`（已改）
- `run_pipeline(args, phase_callback=None, progress_callback=None, cancel_event=None)`

### 不改的文件
- `glossary_core.py` — 纯逻辑，不需要改
- `glossary_helper.py` — 数据处理，不需要改
- `glossary_lock.py` — GUI 自身保证单任务运行
- `cfg.local.json` — 结构不变

---

## 文件清单

```
agent-check/
├── gui_main.py          # 应用入口 — QApplication + MainWindow + 左侧栏
├── gui_tabs.py          # 四个页面 UI — SettingsTab/PromptTab/ReviewTab/LogTab
├── gui_worker.py        # 后台线程 — PipelineWorker(QThread) + ConnectionTestWorker
├── gui_bridge.py        # 桥接层 — StderrRedirector + StdoutCapture
├── gui_config.py        # 配置管理 — 读写 cfg.local.json + 打包路径兼容
├── gui_styles.py        # 样式 — QSS 样式表（浅色主题）+ 日志颜色映射
├── gui_run_state.py     # 运行状态管理 — 状态文件 + 产物缓存
├── requirements.txt     # 依赖声明
├── build.spec           # PyInstaller 打包配置
└── build.bat            # 一键打包脚本
```

---

## 打包方案：PyInstaller 单目录模式

- **选单目录 (--onedir)** 而非单文件：启动快（不用解压），cfg.local.json 在 exe 旁可直接编辑
- 排除 PySide6 不需要的子模块（QtWebEngine/Qt3D/QtMultimedia/QtQuick）节省 50MB+
- 预计产物：**70-90MB**（zip 压缩后 30-40MB）
- 分发方式：zip 压缩，用户解压后双击 `术语校对工具.exe`

---

## 下一阶段实施步骤

### Step A: UI 重构（✅ 已完成 #027）

改动文件及内容：

| 文件 | 改动内容 |
|------|---------|
| `gui_styles.py` | 阴影柔和化、辅助文字样式、Stepper 样式、日志等宽字体、日志标签颜色、折叠面板样式 |
| `gui_main.py` | 侧边栏标题去重（"韩中校对" + 底部版本号）、去掉 QStatusBar |
| `gui_tabs.py` — SettingsTab | 合并两组 API 为一张卡片、测试按钮各自紧贴 API 区域、文件检测从 ReviewTab 迁入并绑定目录变更自动触发 |
| `gui_tabs.py` — PromptTab | 文本域去 maxHeight 限制、辅助文字弱化样式、文件操作按钮精简 |
| `gui_tabs.py` — ReviewTab | Phase 复选框 → Stepper 步骤条、操作按钮主次分级、运行参数折叠面板、进度动作详情、失败重试移到结果摘要区 |
| `gui_tabs.py` — LogTab | 工具栏移到日志区右上角、等宽字体、标签颜色着色 |

### Step A-2: 每卡独立保存/重置（✅ 已完成 #028）

| 文件 | 改动内容 |
|------|---------|
| `gui_tabs.py` | 每张卡片独立保存/重置按钮、导航"提示词"改名、移除运行参数折叠面板 |
| `gui_main.py` | 导航文案"Prompt"→"提示词" |

### Step B: 后端 2-Stage 重构（✅ 已完成 #029）

改动文件及内容：

| 文件 | 改动内容 |
|------|---------|
| `gui_worker.py` | 合并 Phase 2+3+4 为 `_run_stage2()`；Phase 1+自动重跑为 `_run_stage1()`；简化 validate 逻辑；新增 `build_fixes_items`/`build_fixes_summary` |
| `gui_run_state.py` | `phase_status` 从 4 key 改为 2 key（"1"/"2"）；兼容旧状态文件；旧 phase→stage 自动映射 |
| `gui_tabs.py` | 新增 `FixesDetailDialog` 修正明细弹窗；接入 `stage_changed` 信号 |
| `tests/` | 更新测试用例适配 2 Stage 模型（19 项通过） |

### Step C: UI 视觉精修（✅ 已完成 #030）

改动文件及内容：

| 文件 | 改动内容 |
|------|---------|
| `gui_styles.py` | 字体栈现代化（Segoe UI 优先）；正文色 #334155；按钮三层级（Primary/Secondary/Ghost）；输入框增高+聚焦光晕；表格无竖线+弱化表头+斑马纹；对话框样式 |
| `gui_tabs.py` | 重置按钮改 ghost 样式；按钮加图标（👁显示/📂浏览/📋复制/📥导出/💾保存/🗑清空/🔄刷新）；FixesDetailDialog 表格去竖线+行高增大+底栏白底 |
| `gui_main.py` | 全局字体 Segoe UI |

### Step D: 打包发布（待实施）

| 文件 | 改动内容 |
|------|---------|
| `build.spec` | 确认 hiddenimports 完整、排除子模块列表 |
| `build.bat` | 打包验证 |

---

## 验证方式

1. **开发阶段**：`python gui_main.py` 启动 GUI，验证所有页面交互和批量校对流程
2. **打包后**：在无 Python 环境的 Windows 机器上解压运行 exe，执行完整校对流程
3. **回归验证**：原 CLI 脚本 `python glossary_pipeline.py --config cfg.local.json` 仍能正常运行（改动向后兼容）

## 关键依赖

```
PySide6>=6.5.0
pandas>=1.5.0
openpyxl>=3.0.0
xlsxwriter>=3.0.0
pyinstaller>=6.0.0  # 开发依赖
```
