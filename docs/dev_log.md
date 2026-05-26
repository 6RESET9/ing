## 2026-05-05

### #047 - 旧规则改名为 legacy 并保留兼容 wrapper

**操作**: 将旧式一致性过滤函数改名为 legacy，避免和当前 pair decision 主逻辑混用。

**本次处理**:
1. 修改 `glossary_review.py`。
   - `filter_consistency_fix_suggestions()` 的主体改名为 `filter_legacy_consistency_fix_suggestions()`。
   - `filter_conflicting_fix_suggestions()` 的主体改名为 `filter_legacy_conflicting_fix_suggestions()`。
   - 原函数名保留为兼容 wrapper，只转发到 legacy 函数。
   - 当前 pair decision 汇总仍只调用 `_pair_decision_fix_result()` 和 `_merge_pair_fixes()`。
2. 修改 `tests/test_glossary_review_pair_decisions.py`。
   - 增加 legacy 函数导入测试。
   - 验证旧式单边建议仍按“未给出整组一致方案”处理。

**为什么这样做**:
- 当前主逻辑已经改为 pair decision，不需要旧式整组过滤器参与判断。
- 旧函数仍可服务历史 JSON、旧脚本导入和手动旧格式修正文件。
- 函数名带 `legacy` 后，后续维护时更容易看出它不是当前主逻辑。

**验证**:
- 已通过：`python -B -m unittest tests.test_glossary_review_fix_parser tests.test_glossary_review_pair_decisions tests.test_gui_worker_guardrails -v`，40 项通过。
- 已通过：`python -B -m unittest tests.test_glossary_core_consistency tests.test_glossary_review_recheck -v`，10 项通过。
- 已通过：`python -B -m py_compile glossary_review.py tests\test_glossary_review_pair_decisions.py`。
- 已通过：`git diff --check`，未发现空白格式错误；命令只输出了 Git 的 LF/CRLF 提示。

### #046 - 旧一致性过滤规则与新 pair decision 分工

**操作**: 梳理旧规则，并把旧式术语修正与新式 pair decision 的自动应用规则分开。

**旧规则逻辑**:
1. 输入是旧式 `{"korean_term": ..., "recommended_translation": ...}` 修正列表。
2. `filter_consistency_fix_suggestions()` 先把所有建议放入 accepted。
3. 对每个一致性问题，如果建议里碰到了短词或长词之一，就要求短词和长词都在建议里。
4. 如果没有同时给出短词和长词，判为“未给出整组一致方案”。
5. 如果同时给出后，套用结果仍不满足“短译文包含在长译文中”，判为“整组修正后仍不一致”。

**新方案规则**:
1. 输入是 pair decision：每个判断都绑定唯一 `short_term / long_term`。
2. `fixes` 只需要写当前 pair 中需要修改的术语，不必重复输出保持不变的术语。
3. `_pair_decision_fix_result()` 只校验当前 pair：套用建议后短译文包含在长译文中，就允许自动写入。
4. `no_change` 只保存判断证据，不参与自动修正。
5. `manual`、格式异常、套用后仍不一致，进入人工审查。
6. 同一术语如果在多个 pair 中得到不同新译文，不自动应用，全部转人工审查。

**本次处理**:
1. 修改 `glossary_review.py`。
   - 更新 `FIX_SUGGESTION_PROMPT`，明确 `fixes` 只写需要修改的韩语术语。
   - 新增 `_merge_pair_fixes()`，合并自动修正时检查同一术语是否出现不同新译文。
   - 同一术语出现不同新译文时，移除已接受修正，并把相关 pair 放入人工审查。
2. 新增 `tests/test_glossary_review_pair_decisions.py`。
   - 验证提示词已说明只写需要修改的术语。
   - 验证同一术语在不同 pair 中出现不同建议时不会自动应用。

**验证**:
- 已通过：`python -B -m unittest tests.test_glossary_review_fix_parser tests.test_glossary_review_pair_decisions tests.test_gui_worker_guardrails -v`，39 项通过。
- 已通过：`python -B -m unittest tests.test_glossary_core_consistency tests.test_glossary_review_recheck -v`，10 项通过。
- 已通过：`python -B -m py_compile glossary_review.py tests\test_glossary_review_fix_parser.py tests\test_glossary_review_pair_decisions.py`。
- 已通过：`git diff --check`，未发现空白格式错误；命令只输出了 Git 的 LF/CRLF 提示。

### #045 - pair decision 单边建议可自动应用

**操作**: 修正“模型已经给出建议，但进入人工审查”的一致性处理问题。

**用户问题**:
- 人工审查表中出现 `유상 / 김유상`、`종배 / 김종배`、`주호 / 신주호` 等 pair。
- 建议列已经有 `유상: 有尚`、`종배: 钟夷`、`주호: 主浩`，但仍被标为“未给出整组一致方案”。

**原因**:
- 上一次改为 pair decision 后，`summarize_consistency_decisions()` 仍复用了旧的整组过滤器。
- 旧过滤器要求短词和长词都出现在 `fixes` 中。
- pair decision 场景下，模型常常只给需要改的那一个词；如果另一个词当前译文已正确，这种单边建议套用后已经满足一致性，应该自动应用。

**本次处理**:
1. 修改 `glossary_review.py`。
   - 新增 `_pair_decision_fix_result()`。
   - 对 `fix` decision，只取当前 pair 里的建议项。
   - 套用建议后，如果短译文包含在长译文中，就写入 `fixes_template.json`。
   - 如果套用后仍不一致，才进入人工审查。
2. 修改 `tests/test_glossary_review_fix_parser.py`。
   - 新增 `유상 / 김유상` 型回归测试。
   - 覆盖“只建议改短词，长词保持原译文，套用后已一致”的情况。

**验证**:
- 已通过：`python -B -m unittest tests.test_glossary_review_fix_parser tests.test_gui_worker_guardrails -v`，37 项通过。
- 已通过：`python -B -m unittest tests.test_glossary_core_consistency tests.test_glossary_review_recheck -v`，10 项通过。
- 已通过：`python -B -m py_compile glossary_review.py tests\test_glossary_review_fix_parser.py`。
- 已通过：`git diff --check`，未发现空白格式错误；命令只输出了 Git 的 LF/CRLF 提示。

### #044 - 一致性修正改为 cluster 上下文与 pair decision

**操作**: 将一致性修正从“按术语修正建议”改为“按关联 cluster 审查、逐 pair 记录判断”。

**本次处理**:
1. 修改 `glossary_review.py`。
   - `FIX_SUGGESTION_PROMPT` 改为要求返回 `short_term / long_term / decision / reason / fixes`。
   - 新增 `build_consistency_clusters()`，按共享韩语术语把候选 pair 合成小 cluster。
   - `suggest_consistency_fixes()` 改为按 cluster 分批调用 `consistency_api`，并为每个 pair 记录 `fix / no_change / manual`。
   - `fix` 只产出可自动应用的 `fixes`；`no_change` 只作为判断记录，不再阻止同一长词在其他 pair 中被修正；`manual` 和格式异常进入人工审查。
2. 修改 `gui/worker.py`。
   - 新增 `_consistency_decisions.json` 与缓存产物 `consistency_decisions_output.json`。
   - 阶段二继续写 `fixes_template.json`，其中只包含自动应用修正。
   - 人工审查条目保留 `term_group`、`pair`、pair 原译文、建议译文和判断信息。
3. 修改 `gui/fixes_dialog.py`。
   - 旧修正明细仍显示“术语 / 原译文 / 新译文 / 原因”。
   - 新 pair decision 条目显示“术语组 / 问题 pair / 原译文 / 建议译文 / 原因”。
4. 修改 `glossary_pipeline.py`。
   - 新增 `--consistency-decisions-output`，CLI 摘要中报告该文件名。
5. 修改测试。
   - 增加 pair decision parser 测试。
   - 增加 cluster 分批调用测试，确认 `batch_size=1` 时同一个 cluster 不被拆成两次 API 调用。
   - 增加 GUI artifact 与人工审查展示字段测试。

**为什么这样做**:
- 同一长词可能同时出现在合理 pair 和需修正 pair 中；旧的整组过滤会把合理 pair 当成自动修正的反证，误拒绝真正需要修正的 pair。
- pair decision 能保存“为什么不改”和“为什么要改”两类判断，后续人工审查可以看到完整依据。
- 自动应用仍只读取 `fixes_template.json`，避免把 `manual` 或无效判断写入审查结果。

**验证**:
- 已通过：`python -B -m unittest tests.test_glossary_review_fix_parser tests.test_gui_worker_guardrails -v`，36 项通过。
- 已通过：`python -B -m unittest tests.test_glossary_core_consistency tests.test_glossary_review_recheck -v`，10 项通过。
- 已通过：`python -B -m py_compile glossary_review.py glossary_pipeline.py gui\worker.py gui\fixes_dialog.py tests\test_glossary_review_fix_parser.py tests\test_gui_worker_guardrails.py`。
- 已通过：`git diff --check`，未发现空白格式错误；命令只输出了 Git 的 LF/CRLF 提示。

## 2026-05-04

### #043 - 去除重复 Excel 别名并将 GUI 入口改为 `app.py`

**操作**: 修正 `.run_artifacts` 缓存导致的重复 Excel 文件，并将根目录 GUI 入口从 `gui_main.py` 改为 `app.py`。

**用户问题**:
- 仍然会产生 `log_output.xlsx`、`final_output.xlsx`。
- `gui_main.py` 改名为 `app.py`。

**原因定位**:
- `glossary_output.xlsx` 和 `modified.xlsx` 本身生成是正确的。
- 重复的 `final_output.xlsx` / `log_output.xlsx` 来自 `cache_artifact()`：它按 artifact key 把成功产物复制到 `.run_artifacts/{key}.xlsx`。
- 对 JSON 中间文件来说，缓存别名有用；但对最终 Excel 来说，`final_output` 和 `log_output` 只是内部字段名，不应该变成额外文件。

**本次处理**:
1. 修改 `gui/run_state.py`。
   - `final_output`、`log_output` 加入不缓存列表。
   - 新增 `cleanup_legacy_excel_duplicates()`，清理根目录和 `.run_artifacts` 里的 `final_output.xlsx`、`log_output.xlsx`。
   - 原因：最终 Excel 的真实文件名只应是 `glossary_output.xlsx` 和 `modified.xlsx`。
2. 修改 `gui/worker.py`。
   - 任务准备时和阶段二结束时都会清理旧别名 Excel。
   - 继续记录 `summary["final_output"]` 和 `summary["log_output"]`，但值仍是 `glossary_output.xlsx` 和 `modified.xlsx`，不会再复制成别名文件。
3. 将根目录入口 `gui_main.py` 改为 `app.py`。
   - `app.py` 仍然是薄入口，实际 GUI 实现在 `gui/main.py`。
   - 修改 `build.spec`，PyInstaller 入口改为 `app.py`。
   - 修改 `docs/README.md`，启动命令改为 `python app.py`。
4. 修改测试。
   - 验证 `final_output` 不会被缓存成 `.run_artifacts/final_output.xlsx`。
   - 验证旧的 `final_output.xlsx`、`log_output.xlsx` 会被清理。
   - 验证 `build.spec` 的入口脚本是 `app.py`。

**为什么这样做**:
- 边界意识：`final_output/log_output` 是程序内部字段名，`glossary_output.xlsx/modified.xlsx` 才是用户可见产物名。
- 状态意识：状态记录仍保存这两个产物，但不再复制成第二套文件。
- 异常和失败意识：中间 JSON 仍保留缓存，便于继续和排查；最终 Excel 不参与中间缓存。
- 评测意识：用测试锁住“不能再生成别名 Excel”的行为。

### #042 - 内部运行文件统一放入 `.run_artifacts`

**操作**: 将 GUI 状态文件和阶段 JSON 统一写入 `.run_artifacts`，根目录只保留用户需要打开的输入、配置、最终 Excel 和代码文件。

**用户问题**:
- `.gui_run_state.json`、`_remaining_consistency_issues.json`、`output.json` 是否应该统一放进 `.run_artifacts`？
- 用户测试时不希望根目录继续出现一堆内部 JSON，出错时再按内部文件排查。

**本次处理**:
1. 修改 `gui/run_state.py`。
   - `.gui_run_state.json` 的新位置改为 `.run_artifacts/.gui_run_state.json`。
   - 如果发现旧的根目录 `.gui_run_state.json`，读取或保存状态前自动迁移到 `.run_artifacts`。
   - 原因：运行状态属于程序内部状态，不是用户需要手动编辑的产物；放在根目录会和输入、输出文件混在一起。
2. 修改 `gui/worker.py`。
   - `_review_results.json`、`_review_results_retry.json`、`_failed_entries.json`、`_failed_entries_retry_input.json`、`_pending_entries.json`、`_consistency_issues.json`、`_remaining_consistency_issues.json`、`fixes_template.json` 都改为写入 `.run_artifacts`。
   - 新增旧根目录内部 JSON 迁移函数，将旧的 `_remaining_consistency_issues.json`、`output.json`、`_consistency_data.json` 等移动到 `.run_artifacts`。
   - 保留根目录旧文件读取兼容，避免用户已有旧运行结果不能继续。
   - 原因：阶段 JSON 是机器可读的中间文件，用来继续任务、排查失败、审查 AI 建议；用户日常只需要打开最终 Excel。
3. 修改 `gui/tabs.py`。
   - “重试失败条目”按钮改为检查 `.run_artifacts/_failed_entries.json`。
   - 原因：如果后台已经把失败条目放进 `.run_artifacts`，界面也必须读取同一个位置，否则按钮会误判没有失败条目。
4. 修改 `glossary/helper.py` 与 `glossary_pipeline.py`。
   - CLI 默认中间 JSON 也改为 `.run_artifacts/...`。
   - `parse --output`、一致性提取、检查等写文件前会先创建父目录。
   - 原因：GUI 和 CLI 共用同一套文件约定，避免同一个项目里有两套位置规则。
5. 修改 `.gitignore`。
   - 忽略 `.run_artifacts/`。
   - 同时保留旧根目录内部 JSON 的忽略规则。
   - 原因：内部运行文件不应进入版本管理；旧规则保留是为了兼容用户历史文件。

**为什么这样做**:
- 边界意识：根目录属于项目入口、配置、最终可见产物；`.run_artifacts` 属于程序内部运行文件。二者分开，用户找文件更清楚。
- 状态意识：状态文件仍然保留，只是移动位置；继续任务、暂停、失败恢复不受影响。
- 异常和失败意识：失败条目、未完成条目仍保留为 JSON，便于重试和排查；只是从根目录移到内部目录。
- 可观测意识：审查结果、一致性候选、剩余问题仍可打开查看；位置更统一。
- 评测意识：新增测试验证状态文件写入 `.run_artifacts`、旧状态迁移、旧根目录 JSON 迁移、失败文件位置。
- 演进意识：现在仍用 JSON，保持简单；以后如改 SQLite，可把 `.run_artifacts` 视为内部运行数据边界，再替换内部实现。

**验证**:
- 已通过：`python -m unittest tests.test_gui_run_state tests.test_gui_worker_guardrails -v`，27 项通过。
- 已通过：`python -m py_compile gui\run_state.py gui\worker.py gui\tabs.py glossary\helper.py glossary_pipeline.py glossary_review.py tests\test_gui_run_state.py tests\test_gui_worker_guardrails.py`
- 已通过：`python -m unittest discover -s tests -p "test_*.py" -v`，80 项通过。
- 已通过：`git diff --check`，未发现空白格式错误。

### #041 - 一致性修正后的人工审查入口

**操作**: 在再校对页的“查看修正明细”旁边新增“需要人工审查”按钮；自动修正后只做一次本地一致性复查，但人工审查按钮只展示被拒绝的 AI 修正建议。

**用户问题**:
- 能不能不做第二次 AI 一致性校对，只靠一次算法处理？
- 如何识别“核心群组”？
- 为什么不建议对 `이주은 / 주은이` 这类名字直接做通用核心词抽取？
- 如果 AI 没给出整组一致方案，是否保留提醒人工修正？
- 再校对页能否在“修正明细”旁边加“需要人工审查”按钮，有内容时自动弹出轻量提示？

**本次判断**:
- 不再额外调用一次 AI。自动修正后只调用本地 `check_consistency()` 做确定性复查，成本低，也不会让模型反复改同一批数据。
- 当前“核心群组”先采用一致性检测已经生成的 `short_term / long_term` 问题组。它来自确定性规则，能解释来源，也能写测试。
- 不把所有人名都强行抽核心词，是因为韩语助词、省姓、同名不同姓等情况容易误合并。现在只在明确候选组里处理，避免扩大自动改写范围。
- AI 只有给出同一组问题中短词和长词的完整方案，且套用后短译文包含在长译文里，才允许自动应用。
- 没有整组方案、格式异常、或者修正后仍不一致的 AI 修正建议，不自动改，进入“需要人工审查”按钮。
- 普通本地剩余子串问题只保留在 `_remaining_consistency_issues.json`，不弹窗，不进入人工审查按钮。

**本次改动**:
1. 修改 `glossary_review.py`。
   - `FIX_SUGGESTION_PROMPT` 增加要求：同一组问题必须返回 `short_term` 和 `long_term` 的完整方案；没把握就不输出。
   - `filter_conflicting_fix_suggestions()` 改为只保留整组方案。
   - 如果 AI 只返回其中一个词，即使单看可能通过，也会跳过，避免“马略”被单边改成另一套译名。
2. 修改 `gui/worker.py`。
   - 新增 `build_manual_review_items()`、`build_manual_review_summary()` 和 `build_remaining_issues_summary()`。
   - 阶段二应用修正后，写入 `_remaining_consistency_issues.json`。
   - 被拒绝的 AI 修正建议转成 `manual_review_items` 和 `manual_review_count`，交给 GUI 展示。
   - 普通剩余本地问题只统计为 `remaining_issues_count`。
3. 修改 `gui/tabs.py`。
   - 在结果摘要按钮区增加“需要人工审查”按钮。
   - 任务结束后如果 `manual_review_count > 0`，按钮显示数量并弹出提示。
   - 点击按钮复用明细表格弹窗，展示短词 / 长词、当前译文和问题说明。
4. 修改 `glossary_pipeline.py`。
   - 新增 `--remaining-issues-output`。
   - CLI 使用 `--apply-fixes` 后也会做一次本地复查，并在摘要里报告剩余问题文件。
5. 修改测试。
   - `tests/test_glossary_review_fix_parser.py` 增加“只给单边方案也要跳过”的用例。
   - `tests/test_glossary_review_fix_parser.py` 增加“被拒绝的 AI 修正保留人工审查明细”的用例。
   - `tests/test_gui_worker_guardrails.py` 增加人工审查摘要构造测试，并验证普通本地剩余问题不会进入按钮。
   - `tests/test_glossary_review_recheck.py` 保留“错误修正后仍能被本地复查发现”的保护。

**为什么这样做**:
- “整组方案才自动改”体现边界意识：自动修正只处理能被同一组规则证明的范围，不把局部建议扩展到全表。
- “修后本地复查”体现状态意识：任务不再只有“完成 / 出错”，还会记录剩余本地问题数量。
- “不确定就进入人工审查”体现失败意识：AI 没有把握时不悄悄写入 Excel，避免错误进入最终结果。
- “人工审查只展示被拒绝的 AI 修正”体现可观测意识：按钮里展示的是需要人决策的模型建议，不把机械子串原因刷屏。
- “用马略类单边方案写测试”体现评测意识：以后改提示词或过滤器时，这个错误不会静默回来。
- “当前只做 pair 组，不做全局聚类”体现演进意识：现在先保证现有一致性问题可靠处理；以后如果要处理更复杂的族群、地名体系、组织体系，可以把分组器扩展为独立模块。

**验证**:
- 已通过：`python -m unittest tests.test_glossary_review_fix_parser tests.test_glossary_review_recheck tests.test_gui_worker_guardrails -v`
- 已通过：`python -m py_compile glossary_review.py gui\worker.py gui\tabs.py glossary_pipeline.py tests\test_glossary_review_fix_parser.py tests\test_gui_worker_guardrails.py`

### #041.1 - 恢复 `modified.xlsx` 与人工审查来源修正

**操作**: 修正 #040 / #041 中对用户要求的错误理解。

**用户反馈**:
- 用户原意不是删除日志 Excel，而是不要同时生成两套最终文件。
- 正确用户可见产物应保留 `glossary_output.xlsx` 和 `modified.xlsx`。
- “需要人工审查”不应展示所有 `'短译文' 不是 '长译文' 的子串` 机械原因。

**本次改动**:
1. 恢复 `glossary/helper.py` 独立写入 `modified.xlsx`。
   - `glossary_output.xlsx` 继续作为最终术语表。
   - `modified.xlsx` 继续作为复核日志，包含 `info` 列，便于人物性别复核。
2. 恢复 `gui/worker.py` 的 `LOG_OUTPUT = "modified.xlsx"`。
   - GUI 摘要重新返回 `log_output`。
   - 任务产物重新记录 `modified.xlsx`。
3. 恢复 `glossary_pipeline.py` 的 `--log-output` 参数。
   - CLI 摘要重新返回 `log_output`。
4. 调整人工审查来源。
   - `glossary_review.py` 的过滤函数返回 `accepted` 与 `rejected`。
   - `accepted` 写入 `fixes_template.json` 并自动应用。
   - `rejected` 才进入 GUI 的“需要人工审查”。
   - `_remaining_consistency_issues.json` 仍保留，但只用于排查，不进入弹窗。
5. 修正测试。
   - `tests/test_glossary_info_writeback.py` 重新验证 `modified.xlsx` 存在。
   - `tests/test_gui_worker_guardrails.py` 验证普通本地剩余问题不进入人工审查。
   - `tests/test_glossary_review_fix_parser.py` 验证被拒绝的 AI 修正保留复核明细。

**原因**:
- `modified.xlsx` 是人工复核入口，删除它会破坏用户已有检查习惯。
- 子串问题只是候选信号，不等于模型要求人工处理的审查意见。
- 人工审查按钮应少而准，只提醒“模型想改但程序拒绝自动改”的条目。

### #040 - 单一最终 Excel 与一致性修正防冲突

**操作**: 取消独立 `modified.xlsx` / `log_output.xlsx` 文件，将修改明细写入最终 Excel 的 `Modifications` sheet；同时过滤仍会造成一致性矛盾的 LLM 修正建议。

**用户问题**:
- 目前多少条术语用 JSON 合适，多少条需要上数据库？
- 一致性提取到的条目不多时，全部提取完再让 AI 审阅一次是否合理？
- 如果一致性问题很多，是否也要分批？
- 结果文件只生成一份，`log_output.xlsx` 等文件不需要。
- 示例中 `마리우스 의원` 和 `마르키우스 마리우스 의원` 的修正建议互相矛盾，改了也没有真正解决一致性问题。

**判断**:
- 当前本地桌面工具继续用 JSON 是合理的，只要任务规模还在几千条术语、几十到一两百条一致性问题以内，JSON 的可读性和调试便利性比数据库更有价值。
- 当单次任务进入上万条术语、几百到上千条一致性问题、需要多次暂停恢复、需要长期统计每批耗时和失败原因时，再加 SQLite 更合适。
- 一致性问题不多时，一次让 AI 审阅全部问题是合理的，因为模型能看到同一组问题的整体关系。
- 一致性问题多时必须分批，但分批后要做代码层的最终校验，不能只相信每批 AI 的局部判断。

**本次改动**:
1. 修改 `glossary/helper.py`。
   - 最终只写 `glossary_output.xlsx`。
   - 审查后的最终术语表仍在 `Sheet1`。
   - 修改明细写入同一个 Excel 文件的 `Modifications` sheet。
   - 不再生成单独的 `modified.xlsx` / `log_output.xlsx` 文件。
2. 修改 `gui/worker.py`。
   - 移除 `LOG_OUTPUT` 常量。
   - 不再记录 `log_output` 产物。
   - 任务摘要只返回 `final_output`。
3. 修改 `glossary_pipeline.py`。
   - 移除 `--log-output` 参数。
   - CLI 应用修正后只报告 `final_output`。
4. 修改 `glossary_review.py`。
   - 新增 `filter_conflicting_fix_suggestions()`。
   - 对每批 LLM 修正建议做一致性校验：如果套用建议后，短词译名仍不是长词译名的组成部分，就跳过这组建议。
   - 所有批次合并后，再做一次总校验，防止跨批次建议互相打架。
   - trace 中增加 `filtered_suggestions`，便于排查哪些建议被过滤。
5. 修改测试。
   - `tests/test_glossary_review_fix_parser.py` 增加“马里乌斯 / 马略”矛盾案例。
   - `tests/test_glossary_info_writeback.py` 验证不再生成独立 log 文件，并从最终 Excel 的 `Modifications` sheet 读取修改明细。

**为什么这样做**:
- 只生成一个 Excel：用户只需要打开一个最终产物，审查结果和修改明细都在里面，减少误用文件的可能。
- 过滤矛盾建议：AI 的建议不能直接当成事实，尤其分批审查时，每批可能只看局部上下文。代码必须做最后一道确定性校验。
- 暂不上数据库：当前数据规模还没有到 JSON 管理困难的程度，先保持简单；等状态、统计、恢复和查询需求明显增加，再引入 SQLite。

**数据规模建议**:
- 1 到 3000 条术语：JSON 合适，简单、透明、容易手动检查。
- 3000 到 10000 条术语：仍可用 JSON，但要注意分批、失败恢复、避免整文件频繁读写。
- 10000 条以上，或一致性问题超过 500 条，或需要经常暂停恢复和统计耗时：考虑 SQLite。
- 一致性问题 1 到 80 条：可以一次交给 AI 审阅。
- 一致性问题 80 到 300 条：建议分批，每批 20 到 50 条。
- 一致性问题 300 条以上：必须分批，并保留批次状态、失败重试和最终代码校验。

**工程思维说明**:
- 边界意识：Excel 输出职责放在 `glossary/helper.py`，GUI 和 CLI 只关心最终产物名。
- 状态意识：减少一个用户可见产物后，任务状态里也不再记录 `log_output`。
- 异常和失败意识：AI 给出矛盾修正时，程序跳过该建议，而不是把错误写入最终表。
- 可观测意识：trace 保留原始建议和过滤后的建议，方便解释“为什么这条没有改”。
- 评测意识：用具体矛盾案例写回归测试，避免后续再次引入“改了仍不一致”的问题。
- 演进意识：当前用 JSON 加最终校验；数据量上来后再加 SQLite 管理批次、任务和耗时。

**验证**:
- 已通过：`python -m unittest tests.test_glossary_review_fix_parser tests.test_glossary_info_writeback -v`，13 个测试通过。
- 已通过：`python -m py_compile glossary_review.py glossary\helper.py gui\worker.py glossary_pipeline.py tests\test_glossary_review_fix_parser.py tests\test_glossary_info_writeback.py`
- 已通过：`python -m unittest discover -s tests -p 'test_*.py'`，68 个测试通过。

### #039 - 术语核心文件归位到 glossary 包

**操作**: 将根目录中的术语规则、Excel 辅助和锁文件工具移动到 `glossary/` 包内。

**目标**:
- 让术语业务核心文件和 GUI 文件一样归入清晰目录。
- 保留 `glossary_pipeline.py` 和 `glossary_review.py` 在根目录作为现有公共入口，避免一次改动影响 CLI、GUI 和测试入口。
- 本次只移动模块位置与 import，不改一致性规则、不改 Excel 写入逻辑、不改锁文件行为。

**本次移动**:
- `glossary_core.py` 移动到 `glossary/core.py`。
- `glossary_helper.py` 移动到 `glossary/helper.py`。
- `glossary_lock.py` 移动到 `glossary/lock.py`。
- 新增 `glossary/__init__.py`。

**步骤与原因**:
1. 搜索 `glossary_core`、`glossary_helper`、`glossary_lock` 的引用。
   - 原因：这些文件被审查入口、CLI 编排、GUI 后台线程和测试共用，移动前必须确认所有调用方。
2. 创建 `glossary/` 包。
   - 原因：`core`、`helper`、`lock` 都属于术语处理边界，不应该继续平铺在根目录。
3. 移动三个文件。
   - 原因：按职责归类，`glossary/core.py` 放纯规则，`glossary/helper.py` 放解析与 Excel 产物处理，`glossary/lock.py` 放单实例执行保护。
4. 修正 import。
   - 原因：统一使用 `from glossary.core import ...`、`from glossary import helper as glossary_helper`、`from glossary import lock as glossary_lock`，模块归属更清晰。
5. 更新测试 import。
   - 原因：测试引用真实模块位置，可以帮助后续维护者看到当前代码边界。
6. 更新 `build.spec`。
   - 原因：PyInstaller 需要包含新的 `glossary.core`、`glossary.helper`、`glossary.lock`。
7. 不保留根目录旧包装文件。
   - 原因：用户明确希望不要一个部分到处找；如果继续保留 `glossary_core.py` 包装文件，根目录仍会混入业务实现名字。当前所有内部调用已改成新模块名，因此不需要兼容壳。

**工程思维说明**:
- 边界意识：`glossary/` 现在表达“术语数据处理”边界，`gui/` 表达“桌面界面”边界，`review/` 表达“模型调用与审查辅助”边界。
- 状态意识：`glossary/lock.py` 虽然很小，但它管理任务互斥状态，和业务处理放在同一包，后续查任务执行保护更容易。
- 异常和失败意识：`glossary/helper.py` 负责文件解析、输出写入、修正应用，这些是最容易遇到空文件、格式异常、路径错误的位置；独立成模块后更容易补错误路径测试。
- 可观测意识：这次 devlog 记录了为什么不保留旧包装文件，也记录了公共入口为什么暂时保留。
- 评测意识：移动共享核心文件后必须跑全量 unittest，因为影响 CLI、GUI、review 和 Excel 产物。
- 演进意识：先搬 `core/helper/lock`，暂不搬 `glossary_review.py`，是为了减少公共入口变动。以后可以继续把 `glossary_review.py` 内部编排迁到 `review/runner.py`。

**后续建议**:
- `glossary/helper.py` 仍偏大，后续可以拆成 `glossary/parser.py`、`glossary/excel_writer.py`、`glossary/fixes.py`。
- `glossary_review.py` 仍应继续拆分 prompt、批处理、结果合并，但保留根目录入口一段时间更适合当前项目。

**验证**:
- 已通过：`python -m py_compile glossary\core.py glossary\helper.py glossary\lock.py glossary_review.py glossary_pipeline.py gui\worker.py build.spec`
- 已通过：`python -c "import glossary.core, glossary.helper, glossary.lock, glossary_review, glossary_pipeline; print('ok')"`，输出 `ok`。
- 已通过：`python -m unittest tests.test_glossary_core_consistency tests.test_glossary_context_excerpt tests.test_glossary_helper_log_entry tests.test_glossary_info_writeback -v`，18 个测试通过。
- 已通过：`python -m unittest discover -s tests -p 'test_*.py'`，66 个测试通过。

### #038 - GUI 文件归位到 gui 包

**操作**: 将根目录中的 GUI 相关实现移动到 `gui/` 包内，只保留 `gui_main.py` 作为桌面程序启动入口。

**目标**:
- 让同一类代码放在同一目录，减少查找成本。
- 保持启动方式不变，用户仍可运行 `python gui_main.py`。
- 本次只整理 GUI 文件位置，不改审查规则、不改任务状态文件格式、不改 Excel 产物语义。

**本次移动**:
- `gui_main.py` 主体移动到 `gui/main.py`，根目录 `gui_main.py` 改为薄入口。
- `gui_bridge.py` 移动到 `gui/bridge.py`。
- `gui_config.py` 移动到 `gui/config.py`。
- `gui_prompt_state.py` 移动到 `gui/prompt_state.py`。
- `gui_run_state.py` 移动到 `gui/run_state.py`。
- `gui_styles.py` 移动到 `gui/styles.py`。
- `gui_tabs.py` 移动到 `gui/tabs.py`。
- `gui_widgets.py` 移动到 `gui/widgets.py`。
- `gui_worker.py` 移动到 `gui/worker.py`。

**步骤与原因**:
1. 检查 GUI 文件之间的 import。
   - 原因：移动文件前要先知道谁依赖谁，避免只移动文件却漏掉测试、打包配置或运行入口。
2. 将 GUI 实现文件移动到 `gui/` 包。
   - 原因：GUI 的窗口、页面、样式、状态、后台线程都属于桌面界面部分，放在同一包里更符合边界意识。以后改界面时，不需要在根目录到处找 `gui_*.py`。
3. 修正包内 import。
   - 原因：包内统一使用 `from gui.config import ...`、`from gui.worker import ...` 这类写法，模块关系更清楚，也减少文件改名后的歧义。
4. 只保留 `gui_main.py` 薄入口。
   - 原因：启动入口属于项目级命令，放在根目录可以降低运行成本；但具体窗口实现不应该继续放在根目录。这样既保留旧启动方式，又把实现归类到 `gui/`。
5. 删除根目录旧的 `gui_bridge.py`、`gui_config.py` 等包装文件。
   - 原因：如果根目录继续留一批包装文件，目录还是会显得混乱。测试和代码已经改成 `gui.*` 引用后，这些包装文件就没有继续存在的价值。
6. 修正 `gui/config.py` 的应用目录计算。
   - 原因：文件移动后，源码运行时 `__file__` 指向 `gui/config.py`。如果不修正，程序会去 `gui/cfg.local.json` 找配置；真实配置仍在项目根目录。打包模式仍使用 exe 所在目录。
7. 更新 `build.spec`。
   - 原因：打包时需要显式包含新的 `gui.main`、`gui.worker`、`gui.tabs` 等模块，避免源码环境能运行但 exe 缺模块。
8. 更新 GUI 相关测试 import。
   - 原因：测试应该引用新的真实模块位置，帮助后续维护者看到当前结构，而不是继续依赖旧文件名。

**工程思维说明**:
- 边界意识：根目录只放入口、配置、构建、文档、测试和核心业务入口；GUI 实现统一归入 `gui/`。
- 状态意识：`gui/run_state.py` 现在和 `gui/worker.py` 放在同一包中，任务状态和任务执行的关系更容易阅读。
- 异常和失败意识：本次没有改失败处理逻辑，只移动文件；因此需要靠编译、导入、单元测试确认行为没有被破坏。
- 可观测意识：devlog 记录每一步原因，后续看到这次移动时，不需要靠猜测理解为什么这样分目录。
- 评测意识：本次验证重点是语法、导入、GUI 相关测试、全量 unittest。
- 演进意识：先整理 GUI 文件位置，再考虑拆 `gui/tabs.py` 的三个大页面，避免一次改太多。

**后续建议**:
- 下一步可把 `gui/tabs.py` 继续拆成 `gui/settings_tab.py`、`gui/prompt_tab.py`、`gui/review_tab.py`。
- 再下一步可把 `glossary_core.py`、`glossary_helper.py`、`glossary_lock.py` 归入 `glossary/` 包。
- `glossary_review.py` 仍建议保留旧公共入口一段时间，内部继续拆到 `review/`。

**验证**:
- 已通过：`python -m py_compile gui_main.py gui\main.py gui\bridge.py gui\config.py gui\prompt_state.py gui\run_state.py gui\styles.py gui\tabs.py gui\widgets.py gui\worker.py build.spec`
- 已通过：`python -c "import gui.main, gui.config, gui.worker, gui.tabs; print('ok')"`，输出 `ok`。
- 已通过：`python -m unittest tests.test_gui_prompt_state tests.test_gui_run_state tests.test_gui_worker_guardrails tests.test_glossary_review_prompt_config -v`，31 个测试通过。
- 已通过：`python -m unittest discover -s tests -p 'test_*.py'`，66 个测试通过。

### #037 - 代码分层整理与工程思维说明

**操作**: 按职责拆分 GUI 与审查侧代码，并记录本次学习说明。

**本次目标**:
- 保留现有功能行为，不重写业务规则。
- 先把明显复用或独立的代码从大文件拆出，降低单文件阅读和修改成本。
- 解释为什么当前项目里的纯函数、GUI/CLI 共用能力、任务状态、trace 与测试是工程思维体现。
- 记录“发布包配置、文件过大、一致性产物、阶段命名、SQLite 扩展”等问题的工程原因。

**步骤**:
1. 先运行基线验证：`python -m unittest discover -s tests -p 'test_*.py'`。
   - 原因：拆分代码之前必须确认当前行为有测试保护。否则拆分后失败时，不知道是原本就坏，还是本次改坏。
   - 结果：66 个测试通过。
2. 拆分 GUI 公共组件。
   - 新增 `gui/common.py`：放 `CardFrame`、字段标签、区段标题、分隔线、卡片按钮。
   - 新增 `gui/stepper.py`：放两阶段步骤条 `StepperWidget`。
   - 新增 `gui/fixes_dialog.py`：放修正明细弹窗 `FixesDetailDialog`。
   - 新增 `gui/log_tab.py`：放运行日志页 `LogTab`。
   - 修改 `gui_tabs.py`：保留设置页、提示词页、校对页，并从新模块导入公共组件。
   - 原因：`gui_tabs.py` 原本同时承担多个页面、公共控件、弹窗、日志页。把复用控件和独立页面拆出后，改日志导出不需要翻设置页代码，改修正弹窗也不影响校对页主流程。
3. 修正 GUI 拆分过程中的语法问题。
   - 原因：第一次机械切片后，`gui_tabs.py` 顶部 import 和末尾 `_show_fixes_dialog()` 出现截断。通过 `py_compile` 很快定位到语法行。
   - 经验：搬移大块代码时，不要在插入文本后继续使用旧字符索引切片；更可靠的做法是先计算所有片段，再一次性生成目标文件，或者用更小的补丁。
4. 拆分审查侧 API 与 trace。
   - 新增 `review/api_client.py`：放 API 格式识别、OpenAI/Gemini 请求构造、响应归一化、HTTP 调用、429/普通失败重试、JSON 提取。
   - 新增 `review/trace.py`：放 JSONL trace、文字 trace、组合 trace writer。
   - 修改 `glossary_review.py`：继续导出原有函数名，旧测试和 GUI 不需要改调用方式。
   - 原因：`glossary_review.py` 里原本同时有 prompt、API、trace、批量执行、修正建议。API 供应商适配和 trace 是独立变化原因，先拆出去可以减少主文件复杂度。
5. 更新打包配置。
   - 修改 `build.spec`，新增 `gui.common`、`gui.fixes_dialog`、`gui.log_tab`、`gui.stepper`、`review.api_client`、`review.trace`。
   - 原因：PyInstaller 对动态导入和新包有时识别不全。打包配置显式列出新模块，可以减少 exe 环境下“源码能跑，打包缺模块”的问题。
6. 运行验证。
   - `python -m py_compile glossary_review.py review\api_client.py review\trace.py build.spec gui_tabs.py gui\common.py gui\stepper.py gui\fixes_dialog.py gui\log_tab.py`
   - `python -c "import glossary_review, review.api_client, review.trace, gui_tabs; print('ok')"`
   - `python -m unittest tests.test_glossary_review_api_formats tests.test_glossary_review_trace_txt tests.test_glossary_review_thought_extraction tests.test_glossary_review_fix_parser -v`
   - `python -m unittest discover -s tests -p 'test_*.py'`
   - 原因：语法检查确认文件能解析；导入检查确认模块边界没有断；针对性测试确认 API/trace 旧接口仍可用；全量测试确认拆分没有影响其他功能。

**摘要**:
- `gui_tabs.py` 从约 1142 行降到约 784 行。
- `glossary_review.py` 从约 1030 行降到约 714 行。
- 新增模块：
  - `gui/__init__.py`
  - `gui/common.py`
  - `gui/stepper.py`
  - `gui/fixes_dialog.py`
  - `gui/log_tab.py`
  - `review/__init__.py`
  - `review/api_client.py`
  - `review/trace.py`
- 本次属于保留行为的结构整理，没有改变审查规则、状态文件格式和用户操作入口。

**工程思维说明**:

1. 为什么 `glossary_core.py` 是纯规则函数是好设计？
   - 它主要接收普通 dict/list，输出普通 dict/list，不依赖 GUI、文件路径、网络、Excel。
   - 好处：容易写单元测试，失败时容易定位；规则变更不会牵连 GUI 或 API；以后即使改成 Web 服务，规则层也可以复用。
   - 对应工程思维：边界意识、评测意识。

2. 为什么 GUI 和 CLI 共用审查能力是好设计？
   - GUI 适合日常操作，CLI 适合脚本运行、排查、自动化测试。
   - 两者共用 `glossary_review.py`、`glossary_helper.py`、`glossary_pipeline.py`，意味着核心审查逻辑只有一份。
   - 好处：修一个审查 bug，GUI 和 CLI 同时受益；不会出现“GUI 结果”和“CLI 结果”不一致。
   - 对应工程思维：边界意识、演进意识。

3. 为什么任务状态 `running/paused/error/completed` 是工程思维？
   - 长任务一定会遇到中断、失败、用户取消、继续运行。
   - 如果没有状态，程序只能告诉用户“成功/失败”；有状态后，程序能回答“现在跑到哪一步、能不能继续、失败后从哪里补跑”。
   - 本项目里 `.gui_run_state.json` 记录 active run、阶段状态、可继续任务和成功产物。
   - 好处：用户关闭窗口或任务失败后，不必全部重跑；程序能区分暂停、错误、完成。
   - 对应工程思维：状态意识、异常和失败意识。

4. 为什么需要 `_failed_entries.json`、`_pending_entries.json`、`_review_results.json`？
   - `_review_results.json` 是已经完成的审查结果。
   - `_failed_entries.json` 是调用失败或解析失败的条目。
   - `_pending_entries.json` 是用户取消时还没有跑完的条目。
   - 好处：失败、取消、成功三种中间状态都有载体，继续任务时可以做有依据的恢复。
   - 对应工程思维：状态意识、异常和失败意识。

5. 为什么 trace 是工程思维，不只是调试文件？
   - 文本 trace 主要用于调 prompt，正常情况下可关闭。
   - JSONL trace 更适合后续统计，比如每批发送了什么、模型原始返回是什么、解析后是什么、哪里失败。
   - 好处：当输出不理想时，不只看最终结果，还能追查是哪条 prompt、哪个批次、哪次响应造成的。
   - 对应工程思维：可观测意识、评测意识。

6. 为什么发布包只带模板配置？
   - 真实 API Key 是用户环境信息，不是程序资产。
   - 发布包应带 `cfg.example.json` 或空白 `cfg.local.json`，说明需要哪些字段，但不包含真实 key。
   - 好处：避免密钥泄漏；不同使用者可配置自己的模型、地址、环境变量。
   - 对应工程思维：边界意识、安全意识、异常和失败意识。

7. 什么情况算文件过大，按什么拆？
   - 不是只看行数，而是看一个文件是否有多种变化原因。
   - `gui_tabs.py` 原本同时包含公共控件、多个页面、弹窗和日志；这就是多种变化原因。
   - 拆分原则：按职责拆，不按行数平均拆。公共控件放 `gui/common.py`，步骤条放 `gui/stepper.py`，弹窗放 `gui/fixes_dialog.py`，日志页放 `gui/log_tab.py`。
   - 对应工程思维：边界意识、演进意识。

8. 一致性校对为什么需要审查意见和修正明细？
   - AI 工具不能只给最终 Excel，还要能说明为什么改。
   - `_consistency_issues.json` 是代码规则筛出的候选问题；`fixes_template.json` 是 LLM 二次判断后的建议；`modified.xlsx` 是最终实际改动日志。
   - 好处：用户能复查修改理由；错误修改可以回查来源；后续能用这些样例做回归测试。
   - 对应工程思维：可观测意识、评测意识。

9. 为什么不需要同时产生两套最终 Excel？
   - 如果 `final_output.xlsx/log_output.xlsx` 与 `glossary_output.xlsx/modified.xlsx` 表达的是同一组最终产物，就不应重复生成。
   - 更好的做法：内部变量可以叫 `final_output`、`log_output`，用户可见文件固定为 `glossary_output.xlsx`、`modified.xlsx`。
   - 好处：减少用户困惑，减少文件管理成本。
   - 对应工程思维：边界意识、用户使用边界。

10. 为什么以后数据量上来再考虑 SQLite？
    - 当前 JSON 文件适合本地小规模任务，简单、透明、易手动检查。
    - 当条目数上万、批次数很多、任务需要长时间运行时，JSON 会遇到整文件读写慢、中断恢复复杂、并发写入困难、统计不方便的问题。
    - SQLite 可以保存 run、batch、item、artifact：每批完成就落到数据库，失败批次可精确重试，每批耗时可统计。
    - 这不是为了显得复杂，而是当任务状态、批次状态、失败原因、耗时数据已经超过几个 JSON 文件能清楚管理的范围时，再升级。
    - 对应工程思维：状态意识、可观测意识、演进意识。

**后续建议**:
- 继续拆 `gui_tabs.py`：下一步可以把 `SettingsTab`、`PromptTab`、`ReviewTab` 分别移到 `gui/settings_tab.py`、`gui/prompt_tab.py`、`gui/review_tab.py`。
- 继续拆 `glossary_review.py`：下一步可以把 prompt 构造和批量执行拆到 `review/prompts.py`、`review/batch_runner.py`。
- 统一最终输出命名：保留 `glossary_output.xlsx` 与 `modified.xlsx` 作为用户可见最终产物，避免再产生重复最终文件。
- 修复文档和部分源码注释的中文乱码，降低后续维护成本。

**验证**:
- `python -m unittest discover -s tests -p 'test_*.py'`：66 个测试通过。

---

# 项目开发日志 — 韩中术语校对工具 GUI

> 每一步操作的步骤和摘要记录，方便溯源。

---

## 2026-04-15

### #001 — 项目规划完成

**操作**: 完成 GUI 方案的调研、设计和规划  
**摘要**:
- 探索了整个项目结构和现有代码（glossary_review.py / glossary_core.py / glossary_helper.py / glossary_pipeline.py / glossary_lock.py）
- 确定框架选型为 PySide6（Signal/Slot 天然线程安全，适合长时间后台任务）
- 设计了 4 Tab 界面布局（设置 / Prompt / 校对 / 日志）
- 确定后端通信方案：QThread + Signal + StderrRedirector 日志劫持
- 确定打包方案：PyInstaller 单目录模式，预计 70-90MB
- 确定对现有代码最小侵入改造方案：仅改 2 个文件，新增可选参数，CLI 向后兼容
- 计划新增 9 个文件（gui_main / gui_tabs / gui_worker / gui_bridge / gui_config / gui_styles / requirements.txt / build.spec / build.bat）
- 计划文档写入 `plan.md`

**产出文件**: `plan.md`, `dev_log.md`

---

### #002 — 创建 requirements.txt 并安装 PySide6

**操作**: 声明依赖并安装 GUI 框架  
**摘要**:
- 创建 `requirements.txt`，声明 PySide6>=6.5.0, pandas>=1.5.0, openpyxl>=3.0.0, xlsxwriter>=3.0.0
- `pip install PySide6` 安装成功，版本 6.11.0

**产出文件**: `requirements.txt`

---

### #003 — 微改 glossary_review.py

**操作**: 为现有审查引擎添加 GUI 集成接口  
**摘要**:
- `run_review(args)` → `run_review(args, progress_callback=None, cancel_event=None)`
- `as_completed` 循环中新增进度回调（每完成一个批次调用 callback）
- `as_completed` 循环中新增取消检查（检测 cancel_event 后 shutdown executor）
- `suggest_consistency_fixes()` 新增 `progress_callback=None` 参数
- 所有新增参数默认 None，CLI 调用完全向后兼容
- 总改动: +12 行新增，0 行删改

**改动文件**: `glossary_review.py`

---

### #004 — 微改 glossary_pipeline.py

**操作**: 为流程编排添加 phase/progress/cancel 回调  
**摘要**:
- `invoke_review(args)` → `invoke_review(args, progress_callback=None, cancel_event=None)`
- `maybe_retry_failed()` 透传 progress_callback 和 cancel_event
- `resolve_review_results()` 新增 phase_callback，在 Phase 1 前调用
- `run_pipeline()` 新增 phase_callback/progress_callback/cancel_event，每个 Phase 前调 phase_callback，每步后检查 cancel_event
- CLI 向后兼容

**改动文件**: `glossary_pipeline.py`

---

### #005 — 创建 gui_config.py

**操作**: 配置管理模块  
**摘要**:
- `get_app_dir()` — 兼容开发模式和 PyInstaller 打包（`sys.frozen` 检测）
- `get_config_path()` — 返回 cfg.local.json 完整路径
- `load_gui_config()` — 读取配置，文件不存在时返回默认模板
- `save_gui_config()` — 写回配置
- `DEFAULT_CONFIG` — 完整默认配置结构体

**产出文件**: `gui_config.py`

---

### #006 — 创建 gui_bridge.py

**操作**: 日志劫持桥接层  
**摘要**:
- `StderrRedirector` — 劫持 sys.stderr，解析 `[INFO/WARN/ERROR]` 前缀后通过回调转发，同时保留原始输出
- `StdoutCapture` — 捕获 sys.stdout 文本并通过回调转发
- `OutputRedirector` — 上下文管理器，线程内安装/恢复 stderr 和 stdout 重定向

**产出文件**: `gui_bridge.py`

---

### #007 — 创建 gui_styles.py

**操作**: QSS 深色主题样式  
**摘要**:
- `LOG_COLORS` 字典：INFO=#D4D4D4, WARN=#FFA500, ERROR=#FF4444
- `MAIN_STYLE` 完整 QSS 样式表，覆盖 QTabWidget、QGroupBox、QLineEdit、QSpinBox、QPlainTextEdit、QTextBrowser、QPushButton（含 secondary/danger 变体）、QProgressBar、QCheckBox、QLabel、QStatusBar
- 深色主题风格（VS Code 配色）

**产出文件**: `gui_styles.py`

---

### #008 — 创建 gui_worker.py

**操作**: QThread 后台工作线程  
**摘要**:
- `PipelineWorker(QThread)` — 主工作线程，5 个 Signal（progress_updated / log_message / phase_changed / task_finished / task_error）
- `_run_phases()` 根据用户勾选的 Phase 列表（1-4）依次执行：批量审查 → 自动重跑失败 → 一致性检测 → LLM 修正建议 → 应用修正+输出 Excel
- 支持 retry_only 模式（仅重跑 _failed_entries.json）
- 支持 cancel_event 取消
- `ConnectionTestWorker(QThread)` — 测试 API 连接，发送极小请求验证可达性

**产出文件**: `gui_worker.py`

---

### #009 — 创建 gui_tabs.py

**操作**: 四个 Tab 页 UI 定义  
**摘要**:
- `SettingsTab` — 审查 API + 一致性 API 配置（API Key 密码模式+切换）、并发控制（QSpinBox）、工作目录选择器、保存/重置/测试连接按钮
- `PromptTab` — 作品简介（从文件加载/保存）、审查策略和一致性策略编辑器
- `ReviewTab` — 输入文件自动检测（绿色/红色状态）、Phase 复选框（1-4）、仅重跑失败选项、条目限制下拉、进度条+计时、开始/停止按钮、结果摘要+打开目录
- `LogTab` — QTextBrowser 彩色实时日志、自动滚动、清空、导出日志

**产出文件**: `gui_tabs.py`

---

### #010 — 创建 gui_main.py

**操作**: 应用入口  
**摘要**:
- `MainWindow(QMainWindow)` — 窗口标题、尺寸、QTabWidget 容器
- 按依赖顺序创建 4 个 Tab：settings_tab → log_tab → prompt_tab → review_tab
- 窗口关闭保护（后台任务运行时弹确认框）
- `main()` 函数：高 DPI 支持、QSS 样式加载、窗口显示

**产出文件**: `gui_main.py`

---

### #011 — 创建打包配置

**操作**: PyInstaller spec + 一键打包脚本  
**摘要**:
- `build.spec` — 排除 26 个不需要的 PySide6 子模块（QtWebEngine/Qt3D/QtMultimedia/QtQuick 等），hiddenimports 列出所有项目模块，--onedir 单目录模式，UPX 压缩，console=False
- `build.bat` — 检查/安装 PyInstaller → 执行打包 → 复制空白配置模板到输出目录

**产出文件**: `build.spec`, `build.bat`

---

### #012 — 导入验证通过

**操作**: 验证所有模块可正常导入  
**摘要**:
- 全部 GUI 模块（gui_config / gui_bridge / gui_styles / gui_tabs / gui_worker / gui_main）导入成功
- 全部现有模块（glossary_core / glossary_helper / glossary_review / glossary_pipeline）导入成功
- 函数签名验证正确：
  - `run_review(args, progress_callback=None, cancel_event=None)`
  - `suggest_consistency_fixes(config, review_results, issues, novel_background, batch_size=20, progress_callback=None)`
  - `run_pipeline(args, phase_callback=None, progress_callback=None, cancel_event=None)`

---

### #013 — 修复停止与阶段依赖问题（仅使用本次产物）

**操作**: 修复 GUI 任务执行的阶段依赖、重跑校验、临时文件清理与停止状态回传  
**步骤**:
1. 先补测试：新增 `tests/test_gui_worker_guardrails.py`，覆盖 Phase 组合校验和结果文件选择逻辑
2. 运行测试并确认先失败（缺少 `validate_phase_options` / `pick_review_results_path`）
3. 修改 `gui_worker.py`：新增阶段校验、本次产物选择、重跑失败校验、Excel 输出后清理 JSON
4. 修改 `gui_tabs.py`：启动任务前执行阶段组合校验，不满足时弹窗阻止启动
5. 修正重跑输入文件隔离：避免旧 `_failed_entries.json` 影响“重跑后仍失败”判断
6. 重新运行测试和语法/导入校验，确认通过

**摘要**:
- `validate_phase_options()`：限制 Phase 依赖关系，避免直接用历史文件跑 Phase 2/3/4
- `pick_review_results_path()`：后续阶段只读取本次任务产出的 review 结果
- `cleanup_transient_json()`：在 Phase 4 写出 Excel 后清理 `_review_results*.json/_failed_entries.json/_consistency_issues.json/fixes_template.json`
- `retry_input_path` 机制：重跑前将 `_failed_entries.json` 改名为临时输入，重跑后再看新生成的失败文件
- 取消任务时统一回传 `task_finished(cancelled=True)`，界面不再卡在“运行中...”
- `ReviewTab` 启动前增加校验提示，非法 Phase 组合会直接提示并拒绝执行

**改动文件**: `gui_worker.py`, `gui_tabs.py`, `tests/test_gui_worker_guardrails.py`

**验证**:
- `python -m unittest discover -s tests -p 'test_*.py' -v`（7 项通过）
- `python -m py_compile gui_worker.py gui_tabs.py tests/test_gui_worker_guardrails.py`（通过）
- `python -c "import gui_worker, gui_tabs; print('ok')"`（输出 `ok`）

---

### #014 — 开发日志记录规范补充

**操作**: 明确后续每次改动都记录“步骤 + 摘要”  
**步骤**:
1. 在本次日志中补齐 #013 的完整步骤和摘要
2. 约定后续每条改动记录都包含“步骤”和“摘要”两部分

**摘要**:
- 从本条开始，后续每一步改动都会在 `dev_log.md` 写明“步骤”和“摘要”，保持可追溯

**改动文件**: `dev_log.md`

---

### #019 — 增加运行状态文件与成功产物缓存

**操作**: 新增 GUI 运行状态管理模块，支持“继续任务”和“自动选上次成功产物”  
**步骤**:
1. 新建 `gui_run_state.py`，定义状态文件 `.gui_run_state.json` 与产物缓存目录 `.run_artifacts`
2. 实现状态读写、开始新任务、查找可继续任务、Phase 状态更新函数
3. 实现成功产物缓存与产物解析函数（优先当前任务，其次上次成功缓存）

**摘要**:
- 引入独立状态管理层，避免任务状态散落在 UI 与 worker 内
- 为“继续上次任务”提供可追踪状态
- 为“只勾选后续 Phase”提供上次成功产物自动选择能力

**改动文件**: `gui_run_state.py`

---

### #020 — 修复 Phase 1 检查点与进度统计

**操作**: 修复批次进度溢出，并在取消时写入可继续检查点  
**步骤**:
1. 修改 `glossary_review.run_review()` 支持 `pending_entries` 输入
2. 修正进度回调计数：按“已完成批次数”上报，不再混入失败条目数量
3. 取消任务时写入：
   - 部分结果到 `output`
   - 未完成条目到 `_pending_entries.json`
   - 失败条目到 `_failed_entries.json`（若有）
4. 非取消完成后自动清理 `_pending_entries.json`

**摘要**:
- 进度条超过 100% 的根因已修正
- 停止后可继续所需的数据已落盘，不再只能从头执行

**改动文件**: `glossary_review.py`

---

### #021 — 重构后台执行器：开始新任务/继续任务/阶段解耦

**操作**: 重构 `PipelineWorker`，接入状态文件与产物解析  
**步骤**:
1. 重写 `gui_worker.py`，新增 `mode=new|continue`
2. “开始新任务”时创建新 run 状态并按策略清理临时 JSON
3. “继续任务”时读取可继续 run，按未完成 Phase 继续执行
4. Phase 2/3/4 改为“按可用产物执行”，不再强制要求同次运行先跑前序
5. Excel 输出后清理本轮临时 JSON；成功产物通过 `.run_artifacts` 缓存供后续自动选择
6. 增加 `has_resumable_task(work_dir)` 给 UI 判断继续按钮可用性

**摘要**:
- 任务控制从“单次线性”升级为“可暂停-可继续”
- 后续 Phase 可基于可用产物独立执行
- 产物缓存消除了“清理 JSON 后无法继续复用”的矛盾

**改动文件**: `gui_worker.py`

---

### #022 — 更新校对页交互与回归测试

**操作**: 新增继续按钮、开始新任务确认，并补充状态与校验测试  
**步骤**:
1. 修改 `gui_tabs.py`：
   - 将“开始校对”改为“开始新任务”
   - 新增“继续上次任务”按钮
   - 开始新任务前若存在可继续任务，弹确认框
   - 运行中禁用继续按钮，结束/报错后刷新按钮状态
   - 进度显示加入上限保护（不超过 100%）
2. 更新测试：
   - `tests/test_gui_worker_guardrails.py`：Phase 选择校验（含解耦场景）
   - `tests/test_gui_run_state.py`：状态文件读写、可继续任务、成功产物解析
3. 打包配置补充 `gui_run_state` hidden import

**摘要**:
- UI 已具备“开始新任务 / 继续上次任务 / 停止”三动作
- 回归测试覆盖核心状态逻辑
- 打包时不会漏掉新模块

**改动文件**: `gui_tabs.py`, `tests/test_gui_worker_guardrails.py`, `tests/test_gui_run_state.py`, `build.spec`

**验证**:
- `python -m unittest discover -s tests -p 'test_*.py' -v`（5 项通过）
- `python -m py_compile glossary_review.py gui_run_state.py gui_worker.py gui_tabs.py gui_main.py tests/test_gui_worker_guardrails.py tests/test_gui_run_state.py`（通过）
- `python -c "import gui_worker, gui_tabs, gui_run_state, glossary_review; print('ok')"`（输出 `ok`）

---

### #015 — UI 全面改版：左侧栏 + 浅色卡片风格

**操作**: 根据用户反馈，参考 LinguaGacha 风格重新设计 GUI 界面  
**步骤**:
1. 收集用户 6 条 UI 反馈：导航改左侧、配色丑、图标简陋、字体太小、QGroupBox 框线丑、开始/停止对比色刺眼
2. 完全重写 `gui_styles.py`：深色主题 → 浅色主题，定义完整调色板（蓝色主色调 #3B82F6），卡片圆角+阴影样式，侧边栏选中态蓝色左边框
3. 完全重写 `gui_main.py`：顶部 QTabWidget → 左侧栏 QListWidget + 右侧 QStackedWidget，默认选中"校对"页，页面内容用 QScrollArea 包裹
4. 完全重写 `gui_tabs.py`：所有 QGroupBox → CardFrame（自定义 QFrame + QGraphicsDropShadowEffect），标题加粗置于卡片顶部，开始/停止/重跑/条目限制放同一行，停止按钮改为灰色（悬停变红），字体从 13px 增至 14-15px
5. 导入验证通过

**摘要**:
- 布局：顶部 Tab → **左侧栏导航**（190px 宽，带图标符号 ⚙✏▶☰）
- 配色：深色 → **浅色主题**（背景 #F0F2F5，卡片白色 #FFFFFF，主色蓝 #3B82F6）
- 卡片：QGroupBox → **CardFrame**（圆角 8px + 阴影 blur=12 offset=2），标题加粗 15px 置顶
- 按钮：红蓝对比 → **统一蓝色系**，停止按钮默认灰色悬停变红
- 操作栏：开始/停止/重跑失败/条目限制**放同一行同一张卡片内**
- 字体：全局 14px，卡片标题 15px bold，侧边栏 14px

**改动文件**: `gui_styles.py`(重写), `gui_main.py`(重写), `gui_tabs.py`(重写)

---

### #023 — 修复“开始新任务报错”和“继续任务不可点”

**操作**: 修复 Phase 3 启动时的产物发现逻辑，并允许错误状态任务继续  
**步骤**:
1. 先补失败测试：
   - `tests/test_gui_worker_guardrails.py` 新增本地产物发现测试（`resolve_local_artifact`）
   - `tests/test_gui_run_state.py` 新增 `error` 状态可继续测试
2. 修改 `gui_run_state.py`：
   - `get_resumable_run()` 将 `error` 纳入可继续状态
3. 修改 `gui_worker.py`：
   - 新增 `LOCAL_ARTIFACT_FILES` 与 `resolve_local_artifact()`
   - `_resolve_artifact()` 先查状态缓存，找不到则回退查工作目录已有产物文件
   - 命中回退产物后写回 run artifacts，后续可复用
4. 运行回归测试与语法/导入校验

**摘要**:
- 只勾 Phase 3 时，若工作目录已存在 `_review_results.json` 和 `_consistency_issues.json`，可直接执行，不再报“先跑 Phase 1/2”
- 任务报错后状态为 `error` 也可继续，`继续上次任务`不再长期灰掉

**改动文件**: `gui_run_state.py`, `gui_worker.py`, `tests/test_gui_worker_guardrails.py`, `tests/test_gui_run_state.py`

**验证**:
- `python -m unittest discover -s tests -p 'test_*.py' -v`（8 项通过）
- `python -m py_compile gui_worker.py gui_run_state.py gui_tabs.py glossary_review.py tests/test_gui_worker_guardrails.py tests/test_gui_run_state.py`（通过）
- `python -c "import gui_worker, gui_run_state, gui_tabs; print('ok')"`（输出 `ok`）

---

### #024 — 修复阶段三“修正建议非数组即中断”问题

**操作**: 兼容阶段三 LLM 返回的多种 JSON 结构，避免因格式波动导致整阶段失败  
**步骤**:
1. 先补回归测试 `tests/test_glossary_review_fix_parser.py`，覆盖以下输入：
   - 顶层数组
   - `{"fixes":[...]}` 等字典包裹数组
   - 仅有一个数组值的字典
   - `None`
   - 不含数组的非法字典（应抛 `ValueError`）
2. 修改 `glossary_review.py`：
   - 新增 `extract_fix_suggestion_items(raw_items)` 统一提取建议数组
   - `suggest_consistency_fixes()` 在格式异常时记录 `WARN` 并跳过当前批次，不再抛错终止阶段三
3. 运行测试与语法检查，确认修复已生效

**摘要**:
- 阶段三不再因为“LLM 返回不是纯 JSON 数组”而整段报错退出
- 当返回结构异常时，任务会记录警告并继续处理后续批次

**改动文件**: `glossary_review.py`, `tests/test_glossary_review_fix_parser.py`

**验证**:
- `python -m unittest discover -s tests -p 'test_*.py' -v`（13 项通过）
- `python -m py_compile glossary_review.py gui_worker.py gui_run_state.py gui_tabs.py tests/test_glossary_review_fix_parser.py tests/test_gui_worker_guardrails.py tests/test_gui_run_state.py`（通过）

---

### #025 — 工作流重构设计：4 Phase → 2 Stage

**操作**: 分析现有 4 Phase 流程的问题，设计新的 2 Stage 模型  
**步骤**:
1. 分析现有 Phase 1-4 的执行逻辑：
   - Phase 1（批量审查）内已包含自动重跑失败条目
   - Phase 2（一致性提取）是纯代码 `find_consistency_issues()`，<1 秒完成，无 LLM 调用
   - Phase 3（LLM 修正建议）调用 `consistency_api` 生成修正
   - Phase 4（应用修正+输出 Excel）是纯代码
2. 确认问题：
   - "仅重跑失败条目"独立选项意义不大（不一定有失败条目，Phase 1 已自动重跑）
   - Phase 2 纯代码 <1s，不需要独立为一个阶段让用户感知
   - Phase 3+4 对用户来说是一个操作："检查并修正一致性"
   - Phase 复选框的组合校验复杂，增加认知负担
3. 设计新模型：
   - **阶段一：批量审查** = Phase 1 + 自动重跑
   - **阶段二：一致性校对** = Phase 2（代码提取）+ Phase 3（LLM 修正）+ Phase 4（应用+输出）
4. 确认改动范围：gui_worker.py、gui_run_state.py、gui_tabs.py、tests/

**摘要**:
- 4 Phase 简化为 2 Stage，用户无需理解内部子步骤
- "重跑失败条目"从独立选项移到结果摘要区，仅在有失败时显示
- Phase 2 代码提取自动串联到 Phase 3 LLM 修正，无需用户手动触发
- 设计已写入 `plan.md`

**改动文件**: `plan.md`

---

### #026 — UI 全面优化设计方案

**操作**: 结合 Gemini UI 建议和用户反馈，制定系统性 UI 改版方案  
**步骤**:
1. 收集 Gemini 的 UI 建议（全局设计 + 四个页面优化）
2. 收集用户反馈：文件检测从校对页迁移到设置页工作目录下
3. 综合分析并制定各页面改动方案：
   - **全局**：侧边栏标题去重、选中态增强、卡片阴影柔和化（blur 12→18, alpha 20→12）、去掉 QStatusBar
   - **设置页**：两组 API 合并为一张卡片 + 各自测试按钮就近放置、文件检测从校对页迁入、目录变更自动触发检测、保存/重置固定右下角
   - **Prompt 页**：文本域去 maxHeight 限制、辅助文字弱化（#8c98a4, 12px）、文件操作按钮精简
   - **校对页**：Phase 复选框 → Stepper 步骤条、主次按钮分级、运行参数折叠面板、进度动作详情、失败重试移到结果摘要
   - **日志页**：工具栏移到日志区右上角、等宽字体 Consolas、标签颜色着色（INFO=蓝, ERROR=红）
4. 整合两阶段重构 + UI 优化方案，更新 `plan.md` 完整文档

**摘要**:
- 方案整合了 Gemini 的 6 大类建议 + 用户的文件检测迁移需求 + 两阶段重构
- 侧边栏/卡片/输入控件/按钮/进度/日志均有明确的样式改动规格
- 改动涉及 6 个文件：gui_styles.py、gui_main.py、gui_tabs.py、gui_worker.py、gui_run_state.py、tests/
- 实施分两批：Step A（UI 重构）+ Step B（后端 2-Stage 重构）

**改动文件**: `plan.md`, `dev_log.md`

---

### #027 — Step A 实施：UI 全面重构

**操作**: 实施 UI 重构方案（Stepper 步骤条 / API 合并 / 文件检测迁移 / 日志工具栏优化）  
**步骤**:
1. 重写 `gui_styles.py`：
   - LOG_COLORS：INFO 改为蓝色 #2563EB
   - 侧边栏：未选中项图标颜色降灰 #9CA3AF，hover 恢复
   - 卡片：border-radius 8→10px，阴影 blur 12→18、alpha 20→12（更柔和）
   - cardDesc 辅助文字弱化：12px #8c98a4
   - 新增 sectionTitle、separator、small 按钮、danger 按钮样式
   - TextBrowser 背景改为 #FAFAFA 增加层次
   - 状态栏增加 min-height 和 padding
2. 重写 `gui_main.py`：
   - 侧边栏标题从"术语校对工具"改为"韩中校对"
   - 版本号 v1.0 从标题下方移到侧边栏底部（addStretch → version）
   - 初始文件检测从 `review_tab.check_files()` 改为 `settings_tab.check_files()`
3. 重写 `gui_tabs.py`（约 620 行）：
   - 新增 `StepperWidget`：两阶段流水线步骤条（① 批量审查 → ② 一致性校对 → ✓ 完成），支持点击切换选中、运行中高亮、完成打勾
   - 新增 `CollapsibleSection`：可展开/收起面板（▶/▼ 切换）
   - **SettingsTab**：两组 API 合并为一张"大模型 API 配置"卡片（sectionTitle 分区 + separator 分隔），每组 API 旁各自"测试"小按钮 + ✓/✗ 状态；文件检测从 ReviewTab 迁入工作目录卡片下方（选目录后自动检测）；保存/重置按钮右对齐
   - **PromptTab**：文本域去掉 maxHeight 限制，辅助文字由 QSS cardDesc 弱化，文件操作按钮改 small 样式
   - **ReviewTab**：Phase 1-4 复选框 → StepperWidget；stages→phases 映射（Stage 1→[1]，Stage 2→[2,3,4]）兼容现有 worker；操作区主次分级（开始=蓝主按钮，停止=stop 样式，继续=次级）；条目限制收入折叠面板；进度条上方显示当前动作详情（lbl_action）；"仅重跑失败条目"从独立选项移到结果摘要区的 btn_retry（仅在 _failed_entries.json 存在时显示）
   - **LogTab**：工具栏（自动滚动/清空/导出）移到日志卡片内右上角；日志着色改为标签分色（[INFO] 蓝、[WARN] 橙、[ERROR] 红加粗 + 时间戳灰色 + 正文默认色）
4. 语法检查：三个文件全部 py_compile 通过
5. 导入验证：`import gui_styles, gui_config, gui_bridge, gui_run_state, gui_worker, gui_tabs, gui_main` 全部通过
6. 回归测试：13 项测试全部通过

**摘要**:
- 校对页从 4 个 Phase 复选框改为 2 阶段 Stepper 步骤条，用户无需理解内部子步骤
- 设置页整合了 API 配置和文件检测，选择目录后自动检测所需文件
- 日志页工具栏移到右上角，标签颜色着色提升可读性
- 卡片阴影更柔和，辅助文字更弱化，整体呼吸感更强
- 通过 stages→phases 映射保持与现有 gui_worker.py 的兼容

**改动文件**: `gui_styles.py`(重写), `gui_main.py`(重写), `gui_tabs.py`(重写)

**验证**:
- `python -m py_compile gui_styles.py gui_main.py gui_tabs.py`（通过）
- `python -c "import gui_styles, gui_config, gui_bridge, gui_run_state, gui_worker, gui_tabs, gui_main; print('ok')"`（输出 `ok`）
- `python -m unittest discover -s tests -p 'test_*.py' -v`（13 项通过）

---

### #028 — 每卡独立保存/重置 + 导航重命名 + 移除运行参数

**操作**: 根据用户反馈优化卡片操作粒度、导航文案和校对页简化  
**步骤**:
1. 修改 `gui_tabs.py`：
   - 新增 `_card_buttons(save_slot, reset_slot)` 辅助函数，生成右对齐的"重置+保存"按钮行
   - **SettingsTab**：为"大模型 API 配置"、"并发控制"、"工作目录"三张卡片各添加独立保存/重置（`_save_api/_reset_api`、`_save_concurrency/_reset_concurrency`、`_save_workdir/_reset_workdir`），移除全局"保存配置/重置"按钮行
   - **PromptTab**：为"作品简介"、"审查策略"、"一致性策略"三张卡片各添加独立保存/重置（`_save_background_to_workdir/_reset_background`、`_save_review_policy/_reset_review_policy`、`_save_consist_policy/_reset_consist_policy`），移除全局"保存所有"按钮
   - **ReviewTab**：删除 `CollapsibleSection` 类和"运行参数"折叠面板（含条目限制下拉 `cmb_limit`），`_build_options()` 中 limit 始终为 None
   - 保留 `SettingsTab.save_config()` / `load_config()` 供 ReviewTab 启动任务前调用
2. 修改 `gui_main.py`：
   - 导航项 `"✏  Prompt"` 改为 `"✏  提示词"`
3. 语法检查、导入验证、回归测试全部通过

**摘要**:
- 每张卡片具备独立的"保存/重置"操作，用户修改某一组配置后可立即保存，无需翻到页面底部
- 侧边栏"Prompt"改为中文"提示词"，与其他三个导航项（设置/校对/日志）风格一致
- 移除了条目限制下拉和运行参数折叠面板——校对场景下用户始终校对全部术语，该选项无实际价值

**改动文件**: `gui_tabs.py`, `gui_main.py`

**验证**:
- `python -m py_compile gui_main.py gui_tabs.py gui_styles.py`（通过）
- `python -c "import gui_styles, gui_config, gui_bridge, gui_run_state, gui_worker, gui_tabs, gui_main; print('ok')"`（输出 `ok`）
- `python -m unittest discover -s tests -p 'test_*.py' -v`（13 项通过）

---

### #029 — 后端 2-Stage 重构 + 修正明细摘要接入

**操作**: 按已确认计划完成两阶段后端重构，并把 LLM 修正明细接入“结果摘要”  
**步骤**:
1. 先补测试（红灯）：
   - 更新 `tests/test_gui_worker_guardrails.py`：
     - 新增 `validate_stage_options` 用例（至少一阶段、仅重跑依赖阶段1、拒绝未知阶段、允许仅阶段2）
     - 新增 `build_fixes_items` / `build_fixes_summary` 用例（含“无不一致时 fixes_count=0”）
   - 更新 `tests/test_gui_run_state.py`：
     - `start_new_run` 改为 `stages` 参数断言
     - 新增旧 `phase_status` 映射到新 `stage_status` 的兼容用例
     - 新增 `set_stage_status` 用例
   - 运行 `python -m unittest tests.test_gui_worker_guardrails tests.test_gui_run_state -v`，确认先失败（缺少新接口）
2. 重构 `gui_run_state.py`（状态层）：
   - 运行状态主键从 `phases/phase_status` 切换为 `stages/stage_status`
   - `load_run_state` 增加旧状态兼容映射（读取旧 run 时自动转换为两阶段结构）
   - 新增 `set_stage_status`，并保留 `set_phase_status` 兼容入口
   - `start_new_run` 支持 `stages`（兼容旧 `phases` 输入）
3. 重构 `gui_worker.py`（执行层）：
   - 主执行从 `_run_phase1..4` 改为 `_run_stage1/_run_stage2`
   - 阶段二固定串行：一致性检测 → LLM 修正建议 → 应用修正 → 写 Excel
   - 新增 `validate_stage_options`（并保留 `validate_phase_options` 兼容包装）
   - 新增 `build_fixes_items` 与 `build_fixes_summary`
   - `task_finished.summary` 增加：
     - `fixes_count`
     - `fixes_items`（每项含 `korean_term/recommended_translation/reason/previous_translation`）
4. 重构 `gui_tabs.py`（界面层）：
   - 删除 `stages -> phases` 转换，启动参数改为传 `stages`
   - 修复 Stepper 启动重置行为：重置状态时保留用户已选阶段，避免“点开始后又全选”
   - 新增“查看修正明细”按钮
   - 新增 `FixesDetailDialog`，表格展示术语/原译文/新译文/原因，支持复制 TSV 与导出 CSV
   - 接入阶段信号 `stage_changed`，完成后在摘要显示“修正 X 条”
5. 回归验证（绿灯）：
   - `python -m unittest tests.test_gui_worker_guardrails tests.test_gui_run_state -v`（14 项通过）
   - `python -m unittest discover -s tests -p 'test_*.py' -v`（19 项通过）
   - `python -m py_compile gui_worker.py gui_run_state.py gui_tabs.py tests/test_gui_worker_guardrails.py tests/test_gui_run_state.py`（通过）
   - `python -c "import gui_worker, gui_run_state, gui_tabs; print('ok')"`（输出 `ok`）

**摘要**:
- 后端执行与状态管理都已切换到两阶段模型，旧状态文件可自动识别并转换
- 阶段二执行后，结果摘要可看到修正条数，并可打开弹窗查看完整 LLM 修正明细
- 修正明细不再依赖单独步骤展示，校对结束即可在 GUI 内检查与导出

**改动文件**: `gui_run_state.py`, `gui_worker.py`, `gui_tabs.py`, `tests/test_gui_worker_guardrails.py`, `tests/test_gui_run_state.py`, `dev_log.md`

**验证**:
- `python -m unittest tests.test_gui_worker_guardrails tests.test_gui_run_state -v`（14 项通过）
- `python -m unittest discover -s tests -p 'test_*.py' -v`（19 项通过）
- `python -m py_compile gui_worker.py gui_run_state.py gui_tabs.py tests/test_gui_worker_guardrails.py tests/test_gui_run_state.py`（通过）
- `python -c "import gui_worker, gui_run_state, gui_tabs; print('ok')"`（输出 `ok`）

---

### #030 — UI 视觉精修：字体 / 按钮三层级 / 表格美化 / 输入框优化

**操作**: 根据 Gemini UI 建议进行系统性视觉精修  
**步骤**:
1. 重写 `gui_styles.py`（v3）：
   - 字体栈现代化：`"Segoe UI", "Microsoft YaHei", Arial, sans-serif`
   - 正文颜色从 `#1F2937` 调整为 `#334155`（深灰蓝，避免纯黑生硬感）
   - font-weight 统一：标题 600/700，正文 normal
   - 按钮三层级：
     - **Primary**：bg `#2563EB`，白字，无边框，圆角 8px，padding `8px 20px`，hover `#1D4ED8`
     - **Secondary**：bg `#FFFFFF`，border `1px solid #D1D5DB`，color `#374151`，hover bg `#F3F4F6`
     - **Ghost**（新增）：无背景无边框，color `#6B7280`，hover 时出现浅灰背景
   - 输入框增高：padding `8px 12px`，border `1.5px`，圆角 8px，聚焦 `2px solid #3B82F6`
   - 新增 QTableWidget 样式：无竖线（gridline transparent）、行底横线 `#F1F5F9`、表头弱化（bg `#F8FAFC`，13px，`#64748B`，weight 600）、斑马纹（alternate `#FAFAFA`）
   - 新增 QDialog 样式：bg `#F8FAFC`
   - small 按钮：padding 增至 `5px 14px`，圆角 6px
2. 修改 `gui_tabs.py`：
   - 所有"重置"按钮从 `secondary` 改为 `ghost` 样式
   - 按钮加图标：👁 显示/隐藏、📂 浏览/从文件加载、🔄 刷新检测、💾 保存/保存到文件、📋 复制TSV/查看修正明细、📥 导出CSV/导出、🗑 清空、▶ 开始校对、■ 停止、↻ 继续/重试
   - FixesDetailDialog 重构：去竖线、行高 42px、表头左对齐、底栏白底+顶边框、关闭按钮改 secondary
3. 修改 `gui_main.py`：全局字体从 `Microsoft YaHei` 改为 `Segoe UI`
4. 语法检查、导入验证、回归测试全部通过（19 项）

**摘要**:
- 字体从宋体/微软雅黑切换到 Segoe UI 优先，文字渲染更清晰现代
- 按钮引入三层级体系（Primary/Secondary/Ghost），"重置"不再与"保存"同样醒目
- 所有按钮添加图标前缀，视觉辨识度提升
- 表格去掉密集网格线，只保留行横线 + 弱化表头，呼吸感更强
- 输入框增高与按钮对齐，聚焦态有蓝色边框反馈

**改动文件**: `gui_styles.py`(重写), `gui_tabs.py`, `gui_main.py`

**验证**:
- `python -m py_compile gui_styles.py gui_tabs.py gui_main.py`（通过）
- `python -c "import gui_styles, gui_config, gui_bridge, gui_run_state, gui_worker, gui_tabs, gui_main; print('ok')"`（输出 `ok`）
- `python -m unittest discover -s tests -p 'test_*.py' -v`（19 项通过）

---

### #031 — Prompt 页接入系统提示词可编辑

**操作**: 将审查/一致性阶段的系统提示词开放到 GUI 可编辑，并让运行时读取自定义值  
**步骤**:
1. 修改 `glossary_review.py`：
   - 新增 `PROMPT_KEY_BY_SECTION` 与 `DEFAULT_PROMPT_BY_SECTION`
   - `load_config()` 增加 `system_prompt` 解析：
     - `review_api` 读取 `review_system_prompt`
     - `consistency_api` 读取 `consistency_system_prompt`
     - 未配置或空白时回退到内置默认提示词
   - `review_batch()` 与 `suggest_consistency_fixes()` 统一改为使用 `config["system_prompt"]`
2. 修改 `gui_tabs.py`（PromptTab）：
   - 在“审查策略”卡片新增 `review_system_prompt` 文本框
   - 在“一致性策略”卡片新增 `consistency_system_prompt` 文本框
   - `load_prompts()` 增加默认回填（无配置时显示内置提示词）
   - 保存/重置按钮改为同时处理“系统提示词 + 额外策略”
3. 修改 `gui_config.py`：
   - `DEFAULT_CONFIG` 新增 `review_system_prompt`、`consistency_system_prompt`
4. 新增测试 `tests/test_glossary_review_prompt_config.py`：
   - 未配置系统提示词时使用默认值
   - 配置后使用自定义值
   - 配置为空白字符串时回退默认值
5. 执行验证：
   - 先跑新增测试，再跑全量测试
   - 语法检查与导入检查通过

**摘要**:
- 现在可以在 GUI 的“提示词”页直接编辑系统提示词，不再需要改源码常量
- 运行时会优先读取你保存的系统提示词；留空则自动使用项目内置默认值
- 兼容旧配置文件，不会因为缺少新字段而报错

**改动文件**: `glossary_review.py`, `gui_tabs.py`, `gui_config.py`, `tests/test_glossary_review_prompt_config.py`, `dev_log.md`

**验证**:
- `python -m unittest tests.test_glossary_review_prompt_config -v`（3 项通过）
- `python -m unittest discover -s tests -p 'test_*.py' -v`（22 项通过）
- `python -m py_compile glossary_review.py gui_config.py gui_tabs.py tests/test_glossary_review_prompt_config.py`（通过）
- `python -c "import glossary_review, gui_config, gui_tabs; print('ok')"`（输出 `ok`）

---

### #032 — 提示词收敛：内置必需规则固定 + GUI 仅保留补充策略

**操作**: 按用户要求恢复“必需提示词默认内置”，去掉“额外统一要求”文案，并对审查/一致性同时生效  
**步骤**:
1. 修改 `glossary_review.py`：
   - `build_system_prompt()` 去掉 `"额外统一要求："` 前缀，改为直接拼接：`base_prompt + policy`
   - `load_config()` 不再从配置读取 `review_system_prompt / consistency_system_prompt`
   - 运行时强制使用内置默认：
     - `review_api` 使用 `SYSTEM_PROMPT`
     - `consistency_api` 使用 `FIX_SUGGESTION_PROMPT`
2. 修改 `gui_tabs.py`（PromptTab）：
   - 移除 `review_system_prompt` 与 `consistency_system_prompt` 两个编辑框
   - 页面仅保留 `review_policy / consistency_policy`（补充偏好）
   - 调整文案为“补充偏好（可选）”，去掉“附加到 system prompt 的额外要求”
3. 修改 `gui_config.py`：
   - `DEFAULT_CONFIG` 移除 `review_system_prompt / consistency_system_prompt`
4. 更新测试 `tests/test_glossary_review_prompt_config.py`：
   - 自定义系统提示词配置被忽略，仍走内置默认
   - 新增断言：合并时不再出现“额外统一要求”包装文本
5. 执行回归验证：
   - 新测试与全量测试通过
   - 语法检查与导入检查通过

**摘要**:
- 必需约束（只返回 JSON、字段约束等）重新固定在脚本默认提示词中，不再依赖 GUI 输入
- GUI 只保留补充策略编辑，避免误删关键提示词导致运行异常
- 审查与一致性两条链路已统一采用同样规则

**改动文件**: `glossary_review.py`, `gui_tabs.py`, `gui_config.py`, `tests/test_glossary_review_prompt_config.py`, `dev_log.md`

**验证**:
- `python -m unittest tests.test_glossary_review_prompt_config -v`（4 项通过）
- `python -m unittest discover -s tests -p 'test_*.py' -v`（23 项通过）
- `python -m py_compile glossary_review.py gui_config.py gui_tabs.py tests/test_glossary_review_prompt_config.py`（通过）
- `python -c "import glossary_review, gui_config, gui_tabs; print('ok')"`（输出 `ok`）

---

### #033 — 审查/一致性策略合并改造（可编辑主体 + 内置JSON约束）

**操作**: 按用户要求将“可编辑 prompt”与策略合并到同一输入框，同时将 JSON 字段约束固定内置  
**步骤**:
1. 修改 `glossary_review.py`：
   - 新增可编辑模板常量：
     - `REVIEW_POLICY_TEMPLATE`
     - `CONSISTENCY_POLICY_TEMPLATE`
   - 保留并收敛内置固定约束：
     - `SYSTEM_PROMPT`（审查输出字段约束）
     - `FIX_SUGGESTION_PROMPT`（一致性输出字段约束）
   - `build_system_prompt()` 改为“可编辑策略在前 + 固定约束在后”
   - 新增 `normalize_policy_text()`：
     - 配置为空时自动回填完整默认模板
     - 旧短策略（仅一句偏好）自动并入默认模板，避免覆盖原有必需规则
   - `load_config()` 改为：
     - `policy` 使用 `normalize_policy_text()` 结果
     - `system_prompt` 始终使用内置固定约束（不从 GUI 读取）
2. 修改 `gui_tabs.py`（PromptTab）：
   - 审查/一致性两块文案改为“可编辑策略，JSON 输出约束内置”
   - 两个输入框高度上调，支持直接编辑完整策略模板
   - `load_prompts()` / `reset` 使用 `normalize_policy_text()`，旧配置会自动显示为“模板 + 原补充偏好”
3. 更新测试 `tests/test_glossary_review_prompt_config.py`：
   - 验证默认配置会回填完整策略模板
   - 验证短策略自动并入模板
   - 验证完整策略不被改写
   - 验证组装顺序为“策略在前，固定约束在后”
4. 执行验证：
   - 新测试与全量测试通过
   - 语法检查与导入检查通过

**摘要**:
- 你要求的“审查主体规则 + 个人偏好放在同一个审查策略框里”已实现
- “只返回 JSON 数组、字段列表、不要输出数组外文字”等关键约束已改为脚本内置，不放 GUI，避免误删导致异常
- 一致性链路已按同样方式同步处理

**改动文件**: `glossary_review.py`, `gui_tabs.py`, `tests/test_glossary_review_prompt_config.py`, `dev_log.md`

**验证**:
- `python -m unittest tests.test_glossary_review_prompt_config -v`（5 项通过）
- `python -m unittest discover -s tests -p 'test_*.py' -v`（24 项通过）
- `python -m py_compile glossary_review.py gui_tabs.py tests/test_glossary_review_prompt_config.py`（通过）
- `python -c "import glossary_review, gui_tabs; print('ok')"`（输出 `ok`）

---

### #034 — EXE 打包交付

**操作**: 执行 Windows 打包流程并产出可运行目录  
**步骤**:
1. 读取 `build.bat`，确认打包流程为：安装 PyInstaller → 执行 `pyinstaller --noconfirm build.spec` → 写入 `cfg.local.json` 模板
2. 首次执行 `pyinstaller --noconfirm build.spec` 失败，原因：本机未安装 `pyinstaller`
3. 安装依赖：
   - `pip install pyinstaller`（安装成功，版本 `6.19.0`）
4. 重新执行打包：
   - `pyinstaller --noconfirm build.spec`（成功，输出到 `dist`）
5. 补齐配置模板：
   - 检查 `dist\术语校对工具` 下缺少 `cfg.local.json`
   - 新增模板文件 `dist\术语校对工具\cfg.local.json`
6. 产物检查：
   - `dist\术语校对工具\术语校对工具.exe` 存在，时间戳与本次打包一致

**摘要**:
- 已完成可分发目录打包，主程序与配置模板均已就位
- 运行入口：`dist\术语校对工具\术语校对工具.exe`

**改动文件**: `dist/术语校对工具/cfg.local.json`, `dev_log.md`

**验证**:
- `pyinstaller --noconfirm build.spec`（通过）
- 产物目录：`dist\术语校对工具`
- 程序文件：`dist\术语校对工具\术语校对工具.exe`

---

### #035 — 修改日志补 `info` 列 + 新增调试轨迹 JSONL

**操作**: 按使用反馈补齐 `modified.xlsx` 的 `info` 列，并增加“提示词/原始回复”调试文件输出  
**步骤**:
1. 修改 `glossary_helper.py`：
   - `build_log_entry()` 新增 `info` 字段，取值为术语 `category`
   - 删除/保留/修改三种操作都写入 `info` 列，便于人物条目核对
2. 修改 `glossary_review.py`：
   - 新增 `JsonlTraceWriter`，支持按行写 JSON
   - `load_config()` 支持读取：
     - `review_debug_trace`
     - `consistency_debug_trace`
     - 分段内 `debug_trace`（优先）
   - 审查批次与一致性批次写入调试事件：
     - `messages`
     - `raw_response`
     - `parsed_response`
     - 归一化后的结果
3. 新增测试：
   - `tests/test_glossary_helper_log_entry.py`（校验 `info` 列写入）
   - `tests/test_glossary_review_prompt_config.py` 补充 debug trace 配置读取断言
4. 更新文档 `使用说明.md`：
   - 增加 `review_debug_trace / consistency_debug_trace` 配置说明
   - 增加 `modified.xlsx` 默认包含 `info` 列说明
5. 新增执行约定：
   - 从本次起，每次改动都必须写入 `dev_log.md`，无需额外确认

**摘要**:
- `modified.xlsx` 现在可直接看到 `info` 列，不再缺失人物类别信息
- 可通过 `cfg.local.json` 开启调试轨迹文件，便于排查提示词与模型返回内容
- 已按要求固定“每次改动写开发日志”的执行方式

**改动文件**: `glossary_helper.py`, `glossary_review.py`, `tests/test_glossary_helper_log_entry.py`, `tests/test_glossary_review_prompt_config.py`, `使用说明.md`, `dev_log.md`

**验证**:
- `python -m unittest tests.test_glossary_helper_log_entry -v`（2 项通过）
- `python -m unittest tests.test_glossary_review_prompt_config -v`（7 项通过）
- `python -m unittest tests.test_glossary_review_fix_parser -v`（5 项通过）
- `python -m py_compile glossary_review.py glossary_helper.py`（通过）

---

### #036 — 一致性提取补强：人物归一化包含 + 短上下文进入一致性阶段

**操作**: 修复人物简称/助词写法漏检问题，并让一致性阶段把局部上下文一起交给 LLM 判断  
**步骤**:
1. 先做缺陷定位：
   - 检查 `bug/.run_artifacts/review_results.json`
   - 确认 `이주은 -> 李珠恩` 与 `주은이 -> 周恩` 已存在于批量审查结果
   - 确认旧逻辑只按 `short_term in long_term` 做比较，因此这组词没有进入 `_consistency_issues.json`
2. 先补失败测试 `tests/test_glossary_core_consistency.py`：
   - 复现 `이주은 / 주은이`
   - 增加 `주은은`、`주은이가`、`주은이는` 等人物助词写法
   - 增加两类保护样例：
     - 非人物词条不应因为助词误入候选
     - `김민수 / 박민수` 这类不同姓但同名的人物不应误判
3. 修改 `glossary_core.py`：
   - 在 `normalize_review_item()` 中补写 `context_excerpt`
   - 为人物词条增加：
     - `strip_character_particle()`
     - `get_character_core()`
     - `is_particle_alias()`
   - 一致性判断改为两层：
     - 普通词条继续使用原始字符串直接包含
     - 人物词条使用“归一化后包含/去姓短名”判断
4. 修改 `glossary_review.py`：
   - `build_issue_payload()` 增加 `short_context / long_context`
   - 一致性阶段发给 LLM 的消息体增加“局部上下文摘录”说明
   - 调试文本优先显示 `context_excerpt`
5. 补充上下文相关回归测试 `tests/test_glossary_context_excerpt.py`：
   - 校验 `context_excerpt` 会写入 `review_results`
   - 校验一致性 payload 会带出 `short_context / long_context`
6. 用真实样例复核：
   - 重新把 `bug/.run_artifacts/review_results.json` 喂给 `find_consistency_issues()`
   - 确认 `주은이 -> 이주은` 已进入候选
   - 另外构造 `주은이는 -> 이주은`，确认连续助词写法也能识别
7. 收口整理：
   - 将 `glossary_core.py` 压回 300 行以内
   - 同步更新 `README.md` 与 `使用说明.md`

**摘要**:
- 一致性提取不再只依赖原始字符串包含
- 人物类条目现在能识别省姓、常见助词附着和连续助词写法
- 一致性阶段会把对应术语的短上下文摘录一并送给 LLM，提高判断依据
- 普通词条仍保持严格包含，避免误报泛滥

**改动文件**: `glossary_core.py`, `glossary_review.py`, `tests/test_glossary_core_consistency.py`, `tests/test_glossary_context_excerpt.py`, `README.md`, `使用说明.md`, `dev_log.md`

**验证**:
- `python -m unittest tests.test_glossary_core_consistency tests.test_glossary_context_excerpt -v`（10 项通过）
- `python -m unittest tests.test_glossary_review_trace_txt tests.test_glossary_info_writeback tests.test_glossary_helper_log_entry tests.test_glossary_review_fix_parser -v`（14 项通过）
- `python -m py_compile glossary_core.py glossary_review.py tests/test_glossary_core_consistency.py tests/test_glossary_context_excerpt.py`（通过）
- 样例复核：
  - `bug/.run_artifacts/review_results.json` 中 `주은이 -> 이주은` 已可进入一致性候选
  - 构造样例 `주은이는 -> 이주은` 也可进入一致性候选
