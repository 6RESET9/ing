# -*- coding: utf-8 -*-
"""后台工作线程：PipelineWorker + ConnectionTestWorker。"""

import json
import os
import threading
import time
from argparse import Namespace

from PySide6.QtCore import QThread, Signal

from gui_bridge import OutputRedirector
from gui_run_state import (
    cache_artifact,
    get_resumable_run,
    load_run_state,
    resolve_artifact_path,
    save_artifact,
    save_run_state,
    set_run_status,
    set_stage_status,
    start_new_run,
    workdir_relative_path,
)

REVIEW_OUTPUT = "_review_results.json"
RETRY_OUTPUT = "_review_results_retry.json"
FAILED_OUTPUT = "_failed_entries.json"
RETRY_INPUT = "_failed_entries_retry_input.json"
PENDING_OUTPUT = "_pending_entries.json"
ISSUES_OUTPUT = "_consistency_issues.json"
FIXES_OUTPUT = "fixes_template.json"
FINAL_OUTPUT = "glossary_output.xlsx"
LOG_OUTPUT = "modified.xlsx"

TRANSIENT_JSON_FILES = (
    REVIEW_OUTPUT,
    RETRY_OUTPUT,
    FAILED_OUTPUT,
    RETRY_INPUT,
    PENDING_OUTPUT,
    ISSUES_OUTPUT,
    FIXES_OUTPUT,
)

LOCAL_ARTIFACT_FILES = {
    "review_results": (RETRY_OUTPUT, REVIEW_OUTPUT),
    "issues_output": (ISSUES_OUTPUT,),
    "fixes_output": (FIXES_OUTPUT,),
    "pending_entries": (PENDING_OUTPUT,),
    "final_output": (FINAL_OUTPUT,),
    "log_output": (LOG_OUTPUT,),
}


def normalize_stages(stages):
    """归一化阶段列表，只保留 1/2。"""
    normalized = []
    for item in stages or []:
        try:
            stage = int(item)
        except (TypeError, ValueError):
            continue
        if stage in (1, 2) and stage not in normalized:
            normalized.append(stage)
    return normalized


def stages_from_phases(phases):
    """兼容旧 4-phase 输入，映射为 2-stage。"""
    phase_set = set()
    for item in phases or []:
        try:
            phase_set.add(int(item))
        except (TypeError, ValueError):
            continue
    stages = []
    if 1 in phase_set:
        stages.append(1)
    if {2, 3, 4} & phase_set:
        stages.append(2)
    return stages


def validate_stage_options(stages, retry_only=False):
    """校验阶段选择。"""
    raw_values = []
    for item in stages or []:
        try:
            raw_values.append(int(item))
        except (TypeError, ValueError):
            continue

    if not raw_values:
        return "请至少选择一个执行阶段"

    if any(item not in (1, 2) for item in raw_values):
        return "仅支持阶段 1 和 2"

    normalized = normalize_stages(raw_values)
    if retry_only and 1 not in normalized:
        return "仅重跑失败条目必须勾选阶段 1"
    return None


def validate_phase_options(phases, retry_only=False):
    """旧接口兼容。"""
    return validate_stage_options(stages_from_phases(phases), retry_only=retry_only)


def count_failed_entries(path):
    """读取失败条目数量。"""
    if not os.path.exists(path):
        return 0
    with open(path, "r", encoding="utf-8") as file_obj:
        data = json.load(file_obj)
    return len(data) if isinstance(data, list) else 0


def cleanup_transient_json(work_dir, keep_files=None):
    """清理临时 JSON 文件。"""
    keep_set = set(keep_files or [])
    for filename in TRANSIENT_JSON_FILES:
        if filename in keep_set:
            continue
        path = os.path.join(work_dir, filename)
        if os.path.exists(path):
            os.remove(path)


def resolve_local_artifact(work_dir, artifact_key):
    """从工作目录直接发现可用产物文件。"""
    filenames = LOCAL_ARTIFACT_FILES.get(artifact_key, ())
    for filename in filenames:
        candidate = os.path.join(work_dir, filename)
        if os.path.exists(candidate):
            return candidate
    return None


def has_resumable_task(work_dir):
    """是否存在可继续任务。"""
    if not work_dir or not os.path.isdir(work_dir):
        return False
    state = load_run_state(work_dir)
    run_id, _ = get_resumable_run(state)
    return bool(run_id)


def choose_stage1_mode(run_mode, retry_only=False, has_pending=False, has_failed=False):
    """决定阶段一应从未完成批次、失败条目，还是整轮重新开始。"""
    if has_pending:
        return "pending"
    if retry_only:
        return "retry_failed"
    if str(run_mode or "").strip().lower() == "continue" and has_failed:
        return "retry_failed"
    return "full"


def build_fixes_items(fixes, review_results):
    """将修正字典转成可展示摘要条目。"""
    if not isinstance(fixes, dict) or not fixes:
        return []

    review_map = {}
    for item in review_results or []:
        if not isinstance(item, dict):
            continue
        term = str(item.get("korean_term") or "").strip()
        if not term:
            continue
        current = str(item.get("recommended_translation") or item.get("original_translation") or "").strip()
        review_map[term] = current

    items = []
    for term, fix_payload in fixes.items():
        korean_term = str(term or "").strip()
        if not korean_term:
            continue

        recommended_translation = ""
        reason = ""
        if isinstance(fix_payload, (list, tuple)):
            if len(fix_payload) > 0:
                recommended_translation = str(fix_payload[0] or "").strip()
            if len(fix_payload) > 1:
                reason = str(fix_payload[1] or "").strip()
        elif isinstance(fix_payload, dict):
            recommended_translation = str(
                fix_payload.get("recommended_translation")
                or fix_payload.get("translation")
                or ""
            ).strip()
            reason = str(fix_payload.get("reason") or "").strip()
        else:
            recommended_translation = str(fix_payload or "").strip()

        if not recommended_translation:
            continue
        if not reason:
            reason = "LLM 建议统一译名"

        items.append(
            {
                "korean_term": korean_term,
                "recommended_translation": recommended_translation,
                "reason": reason,
                "previous_translation": review_map.get(korean_term, ""),
            }
        )
    return items


def build_fixes_summary(fixes, review_results):
    """构建摘要中展示的修正明细。"""
    fixes_items = build_fixes_items(fixes, review_results)
    return {
        "fixes_count": len(fixes_items),
        "fixes_items": fixes_items,
    }


def _extract_stages_from_options(options):
    stages = normalize_stages(options.get("stages"))
    if stages:
        return stages
    return stages_from_phases(options.get("phases", []))


def _abs_in_work_dir(work_dir, path_value):
    if not path_value:
        return ""
    if os.path.isabs(path_value):
        return path_value
    return os.path.join(work_dir, path_value)


class PipelineWorker(QThread):
    """在 QThread 中运行术语校对管线，通过 Signal 向 GUI 报告进度。"""

    progress_updated = Signal(int, int, str)  # (current, total, message)
    log_message = Signal(str, str)  # (level, message)
    stage_changed = Signal(int, str)  # (stage_index, stage_name)
    phase_changed = Signal(int, str)  # 旧接口兼容
    task_finished = Signal(dict)  # summary dict
    task_error = Signal(str)  # error message

    def __init__(self, config_path, work_dir, options, parent=None):
        super().__init__(parent)
        self.config_path = config_path
        self.work_dir = work_dir
        self.options = dict(options or {})
        self._cancel = threading.Event()
        self._start_time = 0.0
        self._state = None
        self._run_id = None
        self._run_data = None

    def request_stop(self):
        self._cancel.set()

    def _on_progress(self, current, total):
        safe_total = max(int(total), 1)
        safe_current = max(0, min(int(current), safe_total))
        self.progress_updated.emit(safe_current, safe_total, f"批次 {safe_current}/{safe_total}")

    def _on_stage(self, stage_idx, stage_name):
        self.stage_changed.emit(stage_idx, stage_name)
        self.phase_changed.emit(stage_idx, stage_name)

    def _on_log(self, level, message):
        self.log_message.emit(level, message)

    def _on_stdout(self, text):
        """捕获 stdout 中的 JSON 摘要。"""
        pass

    def _emit_finish(self, summary, cancelled):
        elapsed = time.monotonic() - self._start_time
        summary["elapsed_seconds"] = round(elapsed, 1)
        summary["cancelled"] = cancelled
        self.task_finished.emit(summary)

    def _save_state(self):
        save_run_state(self.work_dir, self._state)
        self._run_data = self._state["runs"][self._run_id]

    def _set_run_status(self, status):
        set_run_status(self._state, self._run_id, status)
        self._save_state()

    def _set_stage_status(self, stage_idx, status):
        set_stage_status(self._state, self._run_id, stage_idx, status)
        self._save_state()

    def _record_artifact(self, key, source_path, mark_success=False):
        if not source_path:
            return
        source_abs = source_path
        if not os.path.isabs(source_abs):
            source_abs = os.path.join(self.work_dir, source_abs)
        if not os.path.exists(source_abs):
            return

        run_rel_path = workdir_relative_path(self.work_dir, source_abs)
        save_artifact(self.work_dir, self._state, self._run_id, key, run_rel_path, mark_success=False)
        if mark_success:
            cached_rel = cache_artifact(self.work_dir, source_abs, key)
            if cached_rel:
                self._state["last_success_artifacts"][key] = cached_rel
            else:
                self._state["last_success_artifacts"][key] = run_rel_path
        self._save_state()

    def _resolve_artifact(self, key, required_message=None):
        path = resolve_artifact_path(self.work_dir, self._state, self._run_data, key)
        if not path:
            path = resolve_local_artifact(self.work_dir, key)
            if path:
                self._record_artifact(key, path, mark_success=False)
        if path:
            return path
        if required_message:
            raise FileNotFoundError(required_message)
        return None

    def _pause_summary(self, summary, stage_idx=None, message=None):
        if message:
            self.log_message.emit("WARN", message)
        if stage_idx is not None:
            self._set_stage_status(stage_idx, "paused")
        self._set_run_status("paused")
        summary["cancelled"] = True
        return summary

    def _prepare_run_context(self):
        mode = str(self.options.get("mode", "new")).strip().lower() or "new"
        if mode == "continue":
            self._state = load_run_state(self.work_dir)
            self._run_id, self._run_data = get_resumable_run(self._state)
            if not self._run_id:
                raise FileNotFoundError("没有可继续的任务，请先点击“开始校对”")
            self._set_run_status("running")
            options = dict(self._run_data.get("options", {}))
            background_override = str(self.options.get("background_override") or "").strip()
            if background_override and options.get("background") != background_override:
                options["background"] = background_override
                self._run_data["options"] = dict(options)
                self._save_state()
            stages = normalize_stages(self._run_data.get("stages", []))
            if not stages:
                stages = _extract_stages_from_options(options)
        else:
            options = dict(self.options)
            stages = _extract_stages_from_options(options)
            retry_only = bool(options.get("retry_only", False))
            validation_message = validate_stage_options(stages, retry_only=retry_only)
            if validation_message:
                raise ValueError(validation_message)
            options["work_dir"] = self.work_dir
            options["stages"] = list(stages)
            self._state, self._run_id, self._run_data = start_new_run(
                self.work_dir,
                stages=stages,
                options=options,
            )
            if 1 in stages:
                if retry_only:
                    cleanup_transient_json(
                        self.work_dir,
                        keep_files={REVIEW_OUTPUT, FAILED_OUTPUT},
                    )
                else:
                    cleanup_transient_json(self.work_dir)

        return {
            "mode": mode,
            "stages": stages,
            "retry_only": bool(options.get("retry_only", False)),
            "limit": options.get("limit"),
            "detail": options.get("detail", "output_detail.txt"),
            "background": options.get("background", "简介.txt"),
            "original": options.get("original", "output.xlsx"),
        }

    def _run_stage1(self, review_mod, context, summary):
        stage_status = self._run_data.get("stage_status", {})
        if stage_status.get("1") == "completed":
            return None

        self._set_stage_status(1, "running")
        self._on_stage(1, "阶段一：批量AI审查")

        retry_only = context["retry_only"]
        limit = context["limit"]
        background = context["background"]
        detail = context["detail"]

        pending_path = self._resolve_artifact("pending_entries")
        review_results_path = self._resolve_artifact("review_results")
        stage1_mode = choose_stage1_mode(
            context["mode"],
            retry_only=retry_only,
            has_pending=bool(pending_path and os.path.exists(pending_path)),
            has_failed=os.path.exists(FAILED_OUTPUT),
        )
        args = None

        if stage1_mode == "pending":
            args = Namespace(
                config=self.config_path,
                detail=None,
                retry_failed=None,
                pending_entries=pending_path,
                background=background,
                output=REVIEW_OUTPUT,
                base_results=review_results_path,
                offset=0,
                limit=limit,
            )
            self._on_log("INFO", "检测到未完成批次，继续执行阶段一")
        elif stage1_mode == "retry_failed":
            if not os.path.exists(FAILED_OUTPUT):
                raise FileNotFoundError("未找到 _failed_entries.json，无法重跑失败条目")
            if not review_results_path or not os.path.exists(review_results_path):
                raise FileNotFoundError("未找到 _review_results.json，仅重跑模式需要完整审查结果")
            if os.path.exists(RETRY_INPUT):
                os.remove(RETRY_INPUT)
            os.replace(FAILED_OUTPUT, RETRY_INPUT)
            retry_output = REVIEW_OUTPUT if retry_only else RETRY_OUTPUT
            args = Namespace(
                config=self.config_path,
                detail=None,
                retry_failed=RETRY_INPUT,
                pending_entries=None,
                background=background,
                output=retry_output,
                base_results=review_results_path,
                offset=0,
                limit=limit,
            )
        else:
            args = Namespace(
                config=self.config_path,
                detail=detail,
                retry_failed=None,
                pending_entries=None,
                background=background,
                output=REVIEW_OUTPUT,
                base_results=None,
                offset=0,
                limit=limit,
            )

        try:
            review_mod.run_review(
                args,
                progress_callback=self._on_progress,
                cancel_event=self._cancel,
            )
        finally:
            if os.path.exists(RETRY_INPUT):
                os.remove(RETRY_INPUT)

        if os.path.exists(REVIEW_OUTPUT):
            self._record_artifact("review_results", REVIEW_OUTPUT, mark_success=False)
        if os.path.exists(PENDING_OUTPUT):
            self._record_artifact("pending_entries", PENDING_OUTPUT, mark_success=False)

        if self._cancel.is_set():
            return self._pause_summary(summary, stage_idx=1, message="用户已取消任务")

        if not retry_only and os.path.exists(FAILED_OUTPUT):
            self._on_stage(1, "阶段一：重跑失败条目")
            if os.path.exists(RETRY_INPUT):
                os.remove(RETRY_INPUT)
            os.replace(FAILED_OUTPUT, RETRY_INPUT)
            retry_args = Namespace(
                config=self.config_path,
                detail=None,
                retry_failed=RETRY_INPUT,
                pending_entries=None,
                background=background,
                output=RETRY_OUTPUT,
                base_results=REVIEW_OUTPUT,
                offset=0,
                limit=None,
            )
            try:
                review_mod.run_review(
                    retry_args,
                    progress_callback=self._on_progress,
                    cancel_event=self._cancel,
                )
            finally:
                if os.path.exists(RETRY_INPUT):
                    os.remove(RETRY_INPUT)

            if self._cancel.is_set():
                if os.path.exists(RETRY_OUTPUT):
                    self._record_artifact("review_results", RETRY_OUTPUT, mark_success=False)
                return self._pause_summary(summary, stage_idx=1, message="用户已取消任务")

            if os.path.exists(RETRY_OUTPUT):
                self._record_artifact("review_results", RETRY_OUTPUT, mark_success=False)

        remaining_failed = count_failed_entries(FAILED_OUTPUT)
        if remaining_failed > 0:
            raise RuntimeError(
                f"失败条目自动重跑后仍有 {remaining_failed} 条未清空，请点击“继续上次任务”继续补跑"
            )

        final_review_path = RETRY_OUTPUT if os.path.exists(RETRY_OUTPUT) else REVIEW_OUTPUT
        self._record_artifact("review_results", final_review_path, mark_success=True)
        if os.path.exists(PENDING_OUTPUT):
            os.remove(PENDING_OUTPUT)
        self._set_stage_status(1, "completed")
        summary["review_results"] = final_review_path
        return None

    def _run_stage2(self, review_mod, helper_mod, context, summary):
        stage_status = self._run_data.get("stage_status", {})
        if stage_status.get("2") == "completed":
            return None

        self._set_stage_status(2, "running")
        self._on_stage(2, "阶段二：一致性校对")

        review_results_path = self._resolve_artifact(
            "review_results",
            "未找到可用的审查结果，请先执行阶段一或继续上次任务",
        )
        if self._cancel.is_set():
            return self._pause_summary(summary, stage_idx=2, message="用户已取消任务")

        helper_mod.check_consistency(review_results_path, ISSUES_OUTPUT)
        if not os.path.exists(ISSUES_OUTPUT):
            raise FileNotFoundError("一致性检测完成后未生成 _consistency_issues.json")
        self._record_artifact("issues_output", ISSUES_OUTPUT, mark_success=True)

        with open(ISSUES_OUTPUT, "r", encoding="utf-8") as file_obj:
            issues = json.load(file_obj)
        with open(review_results_path, "r", encoding="utf-8") as file_obj:
            review_results = json.load(file_obj)

        if self._cancel.is_set():
            return self._pause_summary(summary, stage_idx=2, message="用户已取消任务")

        fixes = {}
        if issues:
            background_path = _abs_in_work_dir(self.work_dir, context["background"])
            if not os.path.exists(background_path):
                raise FileNotFoundError(f"未找到背景文件: {context['background']}")
            with open(background_path, "r", encoding="utf-8") as file_obj:
                novel_background = file_obj.read()
            config = review_mod.load_config(self.config_path, "consistency_api")
            fixes = review_mod.suggest_consistency_fixes(
                config,
                review_results,
                issues,
                novel_background,
                progress_callback=self._on_progress,
            )
        else:
            self._on_log("INFO", "无一致性问题，跳过 LLM 修正")

        with open(FIXES_OUTPUT, "w", encoding="utf-8") as file_obj:
            json.dump(fixes, file_obj, ensure_ascii=False, indent=2)
        self._record_artifact("fixes_output", FIXES_OUTPUT, mark_success=True)

        fix_summary = build_fixes_summary(fixes, review_results)
        summary.update(fix_summary)
        summary["issues_count"] = len(issues)

        if self._cancel.is_set():
            return self._pause_summary(summary, stage_idx=2, message="用户已取消任务")

        if fix_summary["fixes_count"] > 0:
            helper_mod.apply_fixes(review_results_path, FIXES_OUTPUT)
            self._on_log("INFO", f"已应用 {fix_summary['fixes_count']} 条修正")
        else:
            self._on_log("INFO", "无修正条目，跳过应用修正")

        original_path = _abs_in_work_dir(self.work_dir, context["original"])
        if not os.path.exists(original_path):
            raise FileNotFoundError(f"未找到原始 Excel 文件: {context['original']}")
        helper_mod.write_results(
            review_results_path,
            FINAL_OUTPUT,
            LOG_OUTPUT,
            original_path,
        )
        self._record_artifact("final_output", FINAL_OUTPUT, mark_success=True)
        self._record_artifact("log_output", LOG_OUTPUT, mark_success=True)
        cleanup_transient_json(self.work_dir)
        self._set_stage_status(2, "completed")
        summary["final_output"] = FINAL_OUTPUT
        summary["log_output"] = LOG_OUTPUT
        return None

    def run(self):
        self._start_time = time.monotonic()
        self._cancel.clear()

        old_cwd = os.getcwd()
        try:
            os.chdir(self.work_dir)
            import glossary_helper
            import glossary_review

            with OutputRedirector(self._on_log, self._on_stdout):
                summary = self._run_stages(glossary_review, glossary_helper)
            if summary is not None:
                self._emit_finish(summary, bool(summary.get("cancelled")))
        except Exception as error:
            if self._state and self._run_id:
                self._set_run_status("error")
            self.task_error.emit(str(error))
        finally:
            os.chdir(old_cwd)

    def _run_stages(self, review_mod, helper_mod):
        context = self._prepare_run_context()
        stages = context["stages"]
        summary = {}

        if 1 in stages:
            cancelled = self._run_stage1(review_mod, context, summary)
            if cancelled:
                return summary
        if 2 in stages:
            cancelled = self._run_stage2(review_mod, helper_mod, context, summary)
            if cancelled:
                return summary

        self._set_run_status("completed")
        summary.setdefault("fixes_count", 0)
        summary.setdefault("fixes_items", [])
        summary["cancelled"] = False
        return summary


class ConnectionTestWorker(QThread):
    """测试 API 连接是否可用。"""

    test_result = Signal(bool, str)  # (success, message)

    def __init__(self, config_path, section="review_api", parent=None):
        super().__init__(parent)
        self.config_path = config_path
        self.section = section

    def run(self):
        try:
            import glossary_review

            config = glossary_review.load_config(self.config_path, self.section)
            messages = [{"role": "user", "content": "请回复ok"}]
            response = glossary_review.call_api(config, messages, timeout=15)
            self.test_result.emit(True, f"连接成功: {response['content'][:50]}")
        except Exception as error:
            self.test_result.emit(False, f"连接失败: {str(error)[:200]}")
