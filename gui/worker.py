# -*- coding: utf-8 -*-
"""后台工作线程：PipelineWorker + ConnectionTestWorker。"""

import json
import os
import threading
import time
from argparse import Namespace

from PySide6.QtCore import QThread, Signal

from glossary.core import describe_translation_mismatch
from gui.bridge import OutputRedirector
from gui.run_state import (
    ARTIFACT_DIR,
    cleanup_legacy_excel_duplicates,
    cleanup_legacy_json_duplicates,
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

ARTIFACT_REL_DIR = ARTIFACT_DIR

REVIEW_OUTPUT = "review_results.json"
RETRY_OUTPUT = "review_results_retry.json"
FAILED_OUTPUT = "_failed_entries.json"
RETRY_INPUT = "_failed_entries_retry_input.json"
PENDING_OUTPUT = "_pending_entries.json"
ISSUES_OUTPUT = "consistency_issues.json"
REMAINING_ISSUES_OUTPUT = "remaining_consistency_issues.json"
CONSISTENCY_DECISIONS_OUTPUT = "consistency_decisions.json"
FIXES_OUTPUT = "auto_fixes.json"
MANUAL_REVIEW_OUTPUT = "manual_review_items.json"
FINAL_OUTPUT = "glossary_output.xlsx"
LOG_OUTPUT = "modified.xlsx"

TRANSIENT_JSON_FILES = (
    RETRY_OUTPUT,
    FAILED_OUTPUT,
    RETRY_INPUT,
    PENDING_OUTPUT,
)

LEGACY_ROOT_ARTIFACT_FILES = (
    REVIEW_OUTPUT,
    RETRY_OUTPUT,
    FAILED_OUTPUT,
    RETRY_INPUT,
    PENDING_OUTPUT,
    ISSUES_OUTPUT,
    REMAINING_ISSUES_OUTPUT,
    CONSISTENCY_DECISIONS_OUTPUT,
    FIXES_OUTPUT,
    MANUAL_REVIEW_OUTPUT,
    "_review_results.json",
    "_review_results_retry.json",
    "_consistency_issues.json",
    "_remaining_consistency_issues.json",
    "_consistency_decisions.json",
    "fixes_template.json",
    "_consistency_data.json",
    "output.json",
)

LEGACY_ARTIFACT_RENAMES = {
    "_review_results.json": REVIEW_OUTPUT,
    "_review_results_retry.json": RETRY_OUTPUT,
    "_consistency_issues.json": ISSUES_OUTPUT,
    "_remaining_consistency_issues.json": REMAINING_ISSUES_OUTPUT,
    "_consistency_decisions.json": CONSISTENCY_DECISIONS_OUTPUT,
    "fixes_template.json": FIXES_OUTPUT,
}

LOCAL_ARTIFACT_FILES = {
    "review_results": (
        os.path.join(ARTIFACT_REL_DIR, RETRY_OUTPUT),
        os.path.join(ARTIFACT_REL_DIR, REVIEW_OUTPUT),
        os.path.join(ARTIFACT_REL_DIR, "_review_results_retry.json"),
        os.path.join(ARTIFACT_REL_DIR, "_review_results.json"),
        RETRY_OUTPUT,
        REVIEW_OUTPUT,
        "_review_results_retry.json",
        "_review_results.json",
    ),
    "issues_output": (
        os.path.join(ARTIFACT_REL_DIR, ISSUES_OUTPUT),
        os.path.join(ARTIFACT_REL_DIR, "_consistency_issues.json"),
        ISSUES_OUTPUT,
        "_consistency_issues.json",
    ),
    "remaining_issues_output": (
        os.path.join(ARTIFACT_REL_DIR, REMAINING_ISSUES_OUTPUT),
        os.path.join(ARTIFACT_REL_DIR, "_remaining_consistency_issues.json"),
        REMAINING_ISSUES_OUTPUT,
        "_remaining_consistency_issues.json",
    ),
    "consistency_decisions_output": (
        os.path.join(ARTIFACT_REL_DIR, CONSISTENCY_DECISIONS_OUTPUT),
        os.path.join(ARTIFACT_REL_DIR, "_consistency_decisions.json"),
        CONSISTENCY_DECISIONS_OUTPUT,
        "_consistency_decisions.json",
    ),
    "fixes_output": (
        os.path.join(ARTIFACT_REL_DIR, FIXES_OUTPUT),
        os.path.join(ARTIFACT_REL_DIR, "fixes_template.json"),
        FIXES_OUTPUT,
        "fixes_template.json",
    ),
    "manual_review_items": (
        os.path.join(ARTIFACT_REL_DIR, MANUAL_REVIEW_OUTPUT),
        MANUAL_REVIEW_OUTPUT,
    ),
    "pending_entries": (os.path.join(ARTIFACT_REL_DIR, PENDING_OUTPUT), PENDING_OUTPUT),
    "final_output": (FINAL_OUTPUT,),
    "log_output": (LOG_OUTPUT,),
}


def artifact_output_path(work_dir, filename):
    return os.path.join(work_dir, ARTIFACT_REL_DIR, filename)


def artifact_output_rel_path(filename):
    return os.path.join(ARTIFACT_REL_DIR, filename)


def remaining_issues_output_path(work_dir):
    return artifact_output_path(work_dir, REMAINING_ISSUES_OUTPUT)


def consistency_decisions_output_path(work_dir):
    return artifact_output_path(work_dir, CONSISTENCY_DECISIONS_OUTPUT)


def manual_review_output_path(work_dir):
    return artifact_output_path(work_dir, MANUAL_REVIEW_OUTPUT)


def failed_output_path(work_dir):
    return artifact_output_path(work_dir, FAILED_OUTPUT)


def stage_output_paths(work_dir):
    return {
        REVIEW_OUTPUT: artifact_output_path(work_dir, REVIEW_OUTPUT),
        RETRY_OUTPUT: artifact_output_path(work_dir, RETRY_OUTPUT),
        FAILED_OUTPUT: artifact_output_path(work_dir, FAILED_OUTPUT),
        RETRY_INPUT: artifact_output_path(work_dir, RETRY_INPUT),
        PENDING_OUTPUT: artifact_output_path(work_dir, PENDING_OUTPUT),
        ISSUES_OUTPUT: artifact_output_path(work_dir, ISSUES_OUTPUT),
        REMAINING_ISSUES_OUTPUT: artifact_output_path(work_dir, REMAINING_ISSUES_OUTPUT),
        CONSISTENCY_DECISIONS_OUTPUT: artifact_output_path(work_dir, CONSISTENCY_DECISIONS_OUTPUT),
        FIXES_OUTPUT: artifact_output_path(work_dir, FIXES_OUTPUT),
        MANUAL_REVIEW_OUTPUT: artifact_output_path(work_dir, MANUAL_REVIEW_OUTPUT),
    }


def _resolve_stage_path(work_dir, filename):
    return stage_output_paths(work_dir)[filename]


def migrate_legacy_root_artifacts(work_dir, filenames=None):
    """Move old root-level internal JSON files into .run_artifacts."""
    if not work_dir or not os.path.isdir(work_dir):
        return
    artifact_dir = os.path.join(work_dir, ARTIFACT_REL_DIR)
    os.makedirs(artifact_dir, exist_ok=True)
    for filename in filenames or LEGACY_ROOT_ARTIFACT_FILES:
        legacy_path = os.path.join(work_dir, filename)
        if not os.path.exists(legacy_path):
            continue
        artifact_name = LEGACY_ARTIFACT_RENAMES.get(filename, filename)
        artifact_path = artifact_output_path(work_dir, artifact_name)
        if os.path.exists(artifact_path):
            os.remove(legacy_path)
        else:
            os.replace(legacy_path, artifact_path)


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
        for path in (
            _resolve_stage_path(work_dir, filename),
            os.path.join(work_dir, filename),
        ):
            if filename in keep_set or path in keep_set:
                continue
            if os.path.exists(path):
                os.remove(path)


def resolve_local_artifact(work_dir, artifact_key):
    """从工作目录直接发现可用产物文件。"""
    filenames = LOCAL_ARTIFACT_FILES.get(artifact_key, ())
    for filename in filenames:
        candidate = filename if os.path.isabs(filename) else os.path.join(work_dir, filename)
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


def build_manual_review_items_from_rejected_fixes(rejected_fixes):
    """Build visible items from AI fixes that were not safe to apply."""
    items = []
    for reason_group, group_items in (rejected_fixes or {}).items():
        for item in group_items or []:
            if not isinstance(item, dict):
                continue
            korean_term = str(item.get("korean_term") or "").strip()
            if not korean_term:
                continue
            reason = str(item.get("reason") or "").strip()
            if reason_group and reason_group not in reason:
                reason = f"{reason_group}: {reason}".strip(": ")
            items.append(
                {
                    "korean_term": korean_term,
                    "previous_translation": str(
                        item.get("previous_translation") or ""
                    ).strip(),
                    "recommended_translation": str(
                        item.get("recommended_translation") or ""
                    ).strip(),
                    "reason": reason,
                    **_manual_review_extra_fields(item),
                }
            )
    return items


def build_manual_review_items(rejected_fixes, review_results=None):
    """Compatibility wrapper for GUI summary tests."""
    return build_manual_review_items_from_rejected_fixes(rejected_fixes)


def _pair_key_from_values(short_term, long_term, pair=""):
    short_text = str(short_term or "").strip()
    long_text = str(long_term or "").strip()
    if short_text or long_text:
        return short_text, long_text
    if " / " in str(pair or ""):
        left, right = str(pair).split(" / ", 1)
        return left.strip(), right.strip()
    return str(pair or "").strip(), ""


def _pair_key_from_item(item):
    return _pair_key_from_values(
        item.get("short_term"),
        item.get("long_term"),
        item.get("pair") or item.get("korean_term"),
    )


def _decision_pair_keys(decisions, decision_value):
    keys = set()
    for item in decisions or []:
        if not isinstance(item, dict):
            continue
        if str(item.get("decision") or "").strip() != decision_value:
            continue
        key = _pair_key_from_values(
            item.get("short_term"),
            item.get("long_term"),
            item.get("pair") or item.get("korean_term"),
        )
        if key != ("", ""):
            keys.add(key)
    return keys


def _manual_remaining_issues(issues, consistency_decisions):
    no_change_pairs = _decision_pair_keys(consistency_decisions, "no_change")
    if not no_change_pairs:
        return issues
    return [
        issue
        for issue in issues or []
        if isinstance(issue, dict) and _pair_key_from_item(issue) not in no_change_pairs
    ]


def _remaining_issue_reason(issue):
    short_term = str(issue.get("short_term") or "").strip()
    long_term = str(issue.get("long_term") or "").strip()
    short_translation = str(issue.get("short_translation") or "").strip()
    long_translation = str(issue.get("long_translation") or "").strip()
    detail = describe_translation_mismatch(short_translation, long_translation)
    if detail:
        detail = f"；{detail}"
    problem = str(issue.get("problem") or "").strip()
    if problem:
        problem = f"；原始问题：{problem}"
    return (
        "本地复查仍不一致："
        f"短词 {short_term} = {short_translation}；"
        f"长词 {long_term} = {long_translation}{detail}{problem}"
    )


def build_manual_review_items_from_remaining_issues(issues):
    items = []
    for issue in issues or []:
        if not isinstance(issue, dict):
            continue
        short_term = str(issue.get("short_term") or "").strip()
        long_term = str(issue.get("long_term") or "").strip()
        if not short_term or not long_term:
            continue
        pair = f"{short_term} / {long_term}"
        previous = (
            f"{str(issue.get('short_translation') or '').strip()} / "
            f"{str(issue.get('long_translation') or '').strip()}"
        )
        items.append(
            {
                "korean_term": pair,
                "term_group": f"{short_term}, {long_term}",
                "group_terms": [short_term, long_term],
                "pair": pair,
                "previous_translation": previous,
                "recommended_translation": "需要人工修正",
                "reason": _remaining_issue_reason(issue),
                "short_term": short_term,
                "long_term": long_term,
                "decision": "remaining",
                "pair_reason": str(issue.get("problem") or "").strip(),
                "pair_decisions": [issue],
            }
        )
    return items


def _compact_duplicate_remaining_reason(reason):
    text = str(reason or "").strip()
    if not text.startswith("本地复查仍不一致："):
        return text
    marker = "；原始问题："
    if marker in text:
        return f"本地复查仍不一致{text[text.index(marker):]}"
    return "本地复查仍不一致"


def _merge_manual_review_items(*groups):
    merged = []
    by_pair = {}
    for group in groups:
        for item in group or []:
            if not isinstance(item, dict):
                continue
            key = _pair_key_from_item(item)
            if key in by_pair:
                existing = by_pair[key]
                reason = str(item.get("reason") or "").strip()
                reason = _compact_duplicate_remaining_reason(reason)
                if reason and reason not in str(existing.get("reason") or ""):
                    existing["reason"] = f"{existing.get('reason', '')}；{reason}".strip("；")
                decisions = item.get("pair_decisions")
                if decisions:
                    existing.setdefault("pair_decisions", []).extend(decisions)
                continue
            copy_item = dict(item)
            by_pair[key] = copy_item
            merged.append(copy_item)
    return merged


def group_rejected_fix_items(items):
    grouped = {}
    for item in items or []:
        if not isinstance(item, dict):
            continue
        reason = str(item.get("reason") or "").strip()
        group_key = reason.split(":", 1)[0].strip() if reason else "需要人工确认"
        if not group_key:
            group_key = "需要人工确认"
        grouped.setdefault(group_key, []).append(item)
    return grouped


def _manual_review_extra_fields(item):
    fields = {}
    for key in (
        "term_group",
        "group_terms",
        "pair",
        "short_term",
        "long_term",
        "decision",
        "pair_reason",
        "pair_decisions",
    ):
        value = item.get(key)
        if value:
            fields[key] = value
    return fields


def normalize_fix_payload(payload):
    if not isinstance(payload, dict):
        return payload or {}, {}
    if "fixes" not in payload and "manual_review_items" not in payload:
        return payload, {}
    rejected_items = payload.get("manual_review_items") or []
    return payload.get("fixes") or {}, group_rejected_fix_items(rejected_items)


def extract_decision_payload(payload):
    if not isinstance(payload, dict):
        return []
    decisions = payload.get("decisions")
    return decisions if isinstance(decisions, list) else []


def build_manual_review_summary(
    rejected_fixes,
    review_results=None,
    remaining_issues=None,
    consistency_decisions=None,
):
    """Build summary data consumed by the review tab."""
    rejected_items = build_manual_review_items_from_rejected_fixes(rejected_fixes)
    manual_issues = _manual_remaining_issues(remaining_issues, consistency_decisions)
    remaining_items = build_manual_review_items_from_remaining_issues(manual_issues)
    items = _merge_manual_review_items(rejected_items, remaining_items)
    return {
        "manual_review_count": len(items),
        "manual_review_items": items,
    }


def build_remaining_issues_summary(issues):
    if not isinstance(issues, list):
        issues = []
    return {
        "remaining_issues_count": len(issues),
    }


def _legacy_remaining_issue_items(issues, review_results):
    items = []
    for issue in issues or []:
        if not isinstance(issue, dict):
            continue
    return items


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
        migrate_legacy_root_artifacts(self.work_dir)
        cleanup_legacy_json_duplicates(self.work_dir)
        cleanup_legacy_excel_duplicates(self.work_dir)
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
                        keep_files={
                            _resolve_stage_path(self.work_dir, REVIEW_OUTPUT),
                            _resolve_stage_path(self.work_dir, FAILED_OUTPUT),
                        },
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
        paths = stage_output_paths(self.work_dir)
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
            has_failed=os.path.exists(paths[FAILED_OUTPUT]),
        )
        args = None

        if stage1_mode == "pending":
            args = Namespace(
                config=self.config_path,
                detail=None,
                retry_failed=None,
                pending_entries=pending_path,
                background=background,
                output=paths[REVIEW_OUTPUT],
                base_results=review_results_path,
                offset=0,
                limit=limit,
            )
            self._on_log("INFO", "检测到未完成批次，继续执行阶段一")
        elif stage1_mode == "retry_failed":
            if not os.path.exists(paths[FAILED_OUTPUT]):
                raise FileNotFoundError("未找到 _failed_entries.json，无法重跑失败条目")
            if not review_results_path or not os.path.exists(review_results_path):
                raise FileNotFoundError("未找到 review_results.json，仅重跑模式需要完整审查结果")
            if os.path.exists(paths[RETRY_INPUT]):
                os.remove(paths[RETRY_INPUT])
            os.replace(paths[FAILED_OUTPUT], paths[RETRY_INPUT])
            retry_output = paths[REVIEW_OUTPUT] if retry_only else paths[RETRY_OUTPUT]
            args = Namespace(
                config=self.config_path,
                detail=None,
                retry_failed=paths[RETRY_INPUT],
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
                output=paths[REVIEW_OUTPUT],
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
            if os.path.exists(paths[RETRY_INPUT]):
                os.remove(paths[RETRY_INPUT])

        if os.path.exists(paths[REVIEW_OUTPUT]):
            self._record_artifact("review_results", paths[REVIEW_OUTPUT], mark_success=False)
        if os.path.exists(paths[PENDING_OUTPUT]):
            self._record_artifact("pending_entries", paths[PENDING_OUTPUT], mark_success=False)

        if self._cancel.is_set():
            return self._pause_summary(summary, stage_idx=1, message="用户已取消任务")

        if not retry_only and os.path.exists(paths[FAILED_OUTPUT]):
            self._on_stage(1, "阶段一：重跑失败条目")
            if os.path.exists(paths[RETRY_INPUT]):
                os.remove(paths[RETRY_INPUT])
            os.replace(paths[FAILED_OUTPUT], paths[RETRY_INPUT])
            retry_args = Namespace(
                config=self.config_path,
                detail=None,
                retry_failed=paths[RETRY_INPUT],
                pending_entries=None,
                background=background,
                output=paths[RETRY_OUTPUT],
                base_results=paths[REVIEW_OUTPUT],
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
                if os.path.exists(paths[RETRY_INPUT]):
                    os.remove(paths[RETRY_INPUT])

            if self._cancel.is_set():
                if os.path.exists(paths[RETRY_OUTPUT]):
                    self._record_artifact("review_results", paths[RETRY_OUTPUT], mark_success=False)
                return self._pause_summary(summary, stage_idx=1, message="用户已取消任务")

            if os.path.exists(paths[RETRY_OUTPUT]):
                self._record_artifact("review_results", paths[RETRY_OUTPUT], mark_success=False)

        remaining_failed = count_failed_entries(paths[FAILED_OUTPUT])
        if remaining_failed > 0:
            raise RuntimeError(
                f"失败条目自动重跑后仍有 {remaining_failed} 条未清空，请点击“继续上次任务”继续补跑"
            )

        final_review_path = paths[RETRY_OUTPUT] if os.path.exists(paths[RETRY_OUTPUT]) else paths[REVIEW_OUTPUT]
        self._record_artifact("review_results", final_review_path, mark_success=True)
        if os.path.exists(paths[PENDING_OUTPUT]):
            os.remove(paths[PENDING_OUTPUT])
        self._set_stage_status(1, "completed")
        summary["review_results"] = final_review_path
        return None

    def _run_stage2(self, review_mod, helper_mod, context, summary):
        paths = stage_output_paths(self.work_dir)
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

        helper_mod.check_consistency(review_results_path, paths[ISSUES_OUTPUT])
        if not os.path.exists(paths[ISSUES_OUTPUT]):
            raise FileNotFoundError("一致性检测完成后未生成 consistency_issues.json")
        self._record_artifact("issues_output", paths[ISSUES_OUTPUT], mark_success=True)

        with open(paths[ISSUES_OUTPUT], "r", encoding="utf-8") as file_obj:
            issues = json.load(file_obj)
        with open(review_results_path, "r", encoding="utf-8") as file_obj:
            review_results = json.load(file_obj)

        if self._cancel.is_set():
            return self._pause_summary(summary, stage_idx=2, message="用户已取消任务")

        fixes = {}
        rejected_fixes = {}
        consistency_decisions = []
        if issues:
            background_path = _abs_in_work_dir(self.work_dir, context["background"])
            if not os.path.exists(background_path):
                raise FileNotFoundError(f"未找到背景文件: {context['background']}")
            with open(background_path, "r", encoding="utf-8") as file_obj:
                novel_background = file_obj.read()
            config = review_mod.load_config(self.config_path, "consistency_api")
            raw_fix_payload = review_mod.suggest_consistency_fixes(
                config,
                review_results,
                issues,
                novel_background,
                progress_callback=self._on_progress,
            )
            fixes, rejected_fixes = normalize_fix_payload(raw_fix_payload)
            consistency_decisions = extract_decision_payload(raw_fix_payload)
        else:
            self._on_log("INFO", "无一致性问题，跳过 LLM 修正")

        with open(paths[CONSISTENCY_DECISIONS_OUTPUT], "w", encoding="utf-8") as file_obj:
            json.dump(consistency_decisions, file_obj, ensure_ascii=False, indent=2)
        self._record_artifact(
            "consistency_decisions_output",
            paths[CONSISTENCY_DECISIONS_OUTPUT],
            mark_success=True,
        )

        with open(paths[FIXES_OUTPUT], "w", encoding="utf-8") as file_obj:
            json.dump(fixes, file_obj, ensure_ascii=False, indent=2)
        self._record_artifact("fixes_output", paths[FIXES_OUTPUT], mark_success=True)

        fix_summary = build_fixes_summary(fixes, review_results)
        summary.update(fix_summary)
        summary["issues_count"] = len(issues)
        summary["consistency_decisions_count"] = len(consistency_decisions)

        if self._cancel.is_set():
            return self._pause_summary(summary, stage_idx=2, message="用户已取消任务")

        if fix_summary["fixes_count"] > 0:
            helper_mod.apply_fixes(review_results_path, paths[FIXES_OUTPUT])
            self._on_log("INFO", f"已应用 {fix_summary['fixes_count']} 条修正")
        else:
            self._on_log("INFO", "无修正条目，跳过应用修正")

        helper_mod.check_consistency(review_results_path, paths[REMAINING_ISSUES_OUTPUT])
        if not os.path.exists(paths[REMAINING_ISSUES_OUTPUT]):
            raise FileNotFoundError("一致性复查完成后未生成 remaining_consistency_issues.json")
        self._record_artifact("remaining_issues_output", paths[REMAINING_ISSUES_OUTPUT], mark_success=True)
        with open(paths[REMAINING_ISSUES_OUTPUT], "r", encoding="utf-8") as file_obj:
            remaining_issues = json.load(file_obj)
        with open(review_results_path, "r", encoding="utf-8") as file_obj:
            updated_review_results = json.load(file_obj)
        summary.update(build_remaining_issues_summary(remaining_issues))
        manual_summary = build_manual_review_summary(
            rejected_fixes,
            updated_review_results,
            remaining_issues,
            consistency_decisions,
        )
        with open(paths[MANUAL_REVIEW_OUTPUT], "w", encoding="utf-8") as file_obj:
            json.dump(manual_summary["manual_review_items"], file_obj, ensure_ascii=False, indent=2)
        self._record_artifact(
            "manual_review_items",
            paths[MANUAL_REVIEW_OUTPUT],
            mark_success=True,
        )
        summary["manual_review_items_output"] = paths[MANUAL_REVIEW_OUTPUT]
        summary.update(manual_summary)
        if manual_summary["manual_review_count"] > 0:
            self._on_log(
                "WARN",
                f"有 {manual_summary['manual_review_count']} 条内容需要人工审查",
            )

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
        cleanup_legacy_excel_duplicates(self.work_dir)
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
            from glossary import helper as glossary_helper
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
        summary.setdefault("manual_review_count", 0)
        summary.setdefault("manual_review_items", [])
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
