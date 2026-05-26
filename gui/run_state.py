# -*- coding: utf-8 -*-
"""GUI 任务状态管理：运行状态、可继续任务、成功产物缓存。"""

import copy
import json
import os
import shutil
import time
import uuid

STATE_FILE = ".gui_run_state.json"
ARTIFACT_DIR = ".run_artifacts"
LEGACY_STATE_FILE = ".gui_run_state.json"
STATE_REL_PATH = os.path.join(ARTIFACT_DIR, STATE_FILE)
LEGACY_EXCEL_DUPLICATE_FILES = ("final_output.xlsx", "log_output.xlsx")
LEGACY_JSON_DUPLICATE_FILES = {
    "issues_output.json": "consistency_issues.json",
    "consistency_decisions_output.json": "consistency_decisions.json",
    "fixes_output.json": "auto_fixes.json",
    "remaining_issues_output.json": "remaining_consistency_issues.json",
}
NON_CACHED_ARTIFACT_KEYS = {"final_output", "log_output"}
ARTIFACT_CACHE_FILENAMES = {
    "review_results": "review_results.json",
    "issues_output": "consistency_issues.json",
    "consistency_decisions_output": "consistency_decisions.json",
    "fixes_output": "auto_fixes.json",
    "remaining_issues_output": "remaining_consistency_issues.json",
    "manual_review_items": "manual_review_items.json",
}
STAGE_KEYS = ("1", "2")
LEGACY_PHASE_KEYS = ("1", "2", "3", "4")

DEFAULT_STATE = {
    "active_run": None,
    "runs": {},
    "last_success_artifacts": {},
}


def _now_text():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _new_run_id():
    return f"{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:8]}"


def _normalize_stages(stages):
    normalized = []
    for item in stages or []:
        try:
            stage = int(item)
        except (TypeError, ValueError):
            continue
        if stage in (1, 2) and stage not in normalized:
            normalized.append(stage)
    return normalized


def _map_legacy_phases_to_stages(phases):
    phase_set = set()
    for item in phases or []:
        try:
            phase_set.add(int(item))
        except (TypeError, ValueError):
            continue
    mapped = []
    if 1 in phase_set:
        mapped.append(1)
    if {2, 3, 4} & phase_set:
        mapped.append(2)
    return mapped


def _merge_phase_statuses(statuses):
    if not statuses:
        return "pending"
    if any(item == "running" for item in statuses):
        return "running"
    if any(item == "paused" for item in statuses):
        return "paused"
    if any(item == "error" for item in statuses):
        return "error"
    if all(item == "completed" for item in statuses):
        return "completed"
    if all(item == "skipped" for item in statuses):
        return "skipped"
    return "pending"


def _normalize_stage_status(run_data, stages):
    stage_status = run_data.get("stage_status", {})
    if not isinstance(stage_status, dict):
        stage_status = {}

    if stage_status:
        normalized = {}
        for key in STAGE_KEYS:
            if key in stage_status:
                normalized[key] = str(stage_status[key])
            else:
                normalized[key] = "pending" if int(key) in stages else "skipped"
        return normalized

    legacy_phase_status = run_data.get("phase_status", {})
    if not isinstance(legacy_phase_status, dict):
        legacy_phase_status = {}

    stage1_status = legacy_phase_status.get("1")
    if stage1_status is None:
        stage1_status = "pending" if 1 in stages else "skipped"

    phase2_values = [
        legacy_phase_status.get("2", "skipped"),
        legacy_phase_status.get("3", "skipped"),
        legacy_phase_status.get("4", "skipped"),
    ]
    stage2_status = _merge_phase_statuses(phase2_values)
    if 2 not in stages:
        stage2_status = "skipped"

    return {"1": str(stage1_status), "2": str(stage2_status)}


def _normalize_run_data(run_data):
    if not isinstance(run_data, dict):
        return None

    normalized = dict(run_data)
    stages = _normalize_stages(normalized.get("stages"))
    if not stages:
        stages = _map_legacy_phases_to_stages(normalized.get("phases", []))
    normalized["stages"] = stages
    normalized["stage_status"] = _normalize_stage_status(normalized, stages)
    normalized["options"] = (
        dict(normalized.get("options", {}))
        if isinstance(normalized.get("options"), dict)
        else {}
    )
    normalized["artifacts"] = (
        dict(normalized.get("artifacts", {}))
        if isinstance(normalized.get("artifacts"), dict)
        else {}
    )
    normalized.pop("phases", None)
    normalized.pop("phase_status", None)
    return normalized


def _normalize_state(data):
    if not isinstance(data, dict):
        return copy.deepcopy(DEFAULT_STATE)

    normalized = copy.deepcopy(DEFAULT_STATE)
    runs = data.get("runs", {})
    if not isinstance(runs, dict):
        runs = {}

    for run_id, run_data in runs.items():
        norm_run = _normalize_run_data(run_data)
        if norm_run is not None:
            normalized["runs"][run_id] = norm_run

    active_run = data.get("active_run")
    normalized["active_run"] = active_run if active_run in normalized["runs"] else None
    artifacts = data.get("last_success_artifacts", {})
    normalized["last_success_artifacts"] = artifacts if isinstance(artifacts, dict) else {}
    return normalized


def get_state_path(work_dir):
    return os.path.join(work_dir, STATE_REL_PATH)


def get_legacy_state_path(work_dir):
    return os.path.join(work_dir, LEGACY_STATE_FILE)


def _ensure_state_dir(work_dir):
    os.makedirs(os.path.dirname(get_state_path(work_dir)), exist_ok=True)


def _migrate_legacy_state_file(work_dir):
    state_path = get_state_path(work_dir)
    legacy_path = get_legacy_state_path(work_dir)
    if not os.path.exists(legacy_path):
        return
    _ensure_state_dir(work_dir)
    if not os.path.exists(state_path):
        shutil.move(legacy_path, state_path)
        return
    legacy_backup_path = os.path.join(
        work_dir,
        ARTIFACT_DIR,
        ".gui_run_state.legacy.json",
    )
    shutil.move(legacy_path, legacy_backup_path)


def load_run_state(work_dir):
    _migrate_legacy_state_file(work_dir)
    path = get_state_path(work_dir)
    if not os.path.exists(path):
        return copy.deepcopy(DEFAULT_STATE)
    with open(path, "r", encoding="utf-8") as file_obj:
        return _normalize_state(json.load(file_obj))


def save_run_state(work_dir, state):
    _migrate_legacy_state_file(work_dir)
    path = get_state_path(work_dir)
    _ensure_state_dir(work_dir)
    with open(path, "w", encoding="utf-8") as file_obj:
        json.dump(_normalize_state(state), file_obj, ensure_ascii=False, indent=2)


def start_new_run(work_dir, stages=None, options=None, phases=None):
    state = load_run_state(work_dir)
    run_id = _new_run_id()
    normalized_stages = _normalize_stages(stages)
    if not normalized_stages:
        normalized_stages = _map_legacy_phases_to_stages(phases or [])

    stage_status = {}
    for key in STAGE_KEYS:
        stage_status[key] = "pending" if int(key) in normalized_stages else "skipped"
    state["runs"][run_id] = {
        "id": run_id,
        "status": "running",
        "created_at": _now_text(),
        "updated_at": _now_text(),
        "stages": list(normalized_stages),
        "stage_status": stage_status,
        "options": dict(options or {}),
        "artifacts": {},
    }
    state["active_run"] = run_id
    save_run_state(work_dir, state)
    return state, run_id, state["runs"][run_id]


def get_active_run(state):
    run_id = state.get("active_run")
    if not run_id:
        return None, None
    run_data = state.get("runs", {}).get(run_id)
    if not isinstance(run_data, dict):
        return None, None
    return run_id, run_data


def get_resumable_run(state):
    run_id, run_data = get_active_run(state)
    if run_id and run_data.get("status") in {"paused", "running", "error"}:
        return run_id, run_data

    candidates = []
    for rid, item in state.get("runs", {}).items():
        if not isinstance(item, dict):
            continue
        if item.get("status") not in {"paused", "error"}:
            continue
        updated_at = item.get("updated_at", "")
        candidates.append((updated_at, rid, item))
    if not candidates:
        return None, None
    candidates.sort(reverse=True)
    _, latest_id, latest_data = candidates[0]
    return latest_id, latest_data


def set_run_status(state, run_id, status):
    run_data = state.get("runs", {}).get(run_id)
    if not isinstance(run_data, dict):
        return
    run_data["status"] = status
    run_data["updated_at"] = _now_text()


def set_stage_status(state, run_id, stage_idx, status):
    run_data = state.get("runs", {}).get(run_id)
    if not isinstance(run_data, dict):
        return
    key = str(int(stage_idx))
    if key not in STAGE_KEYS:
        return
    if "stage_status" not in run_data or not isinstance(run_data["stage_status"], dict):
        run_data["stage_status"] = {}
    run_data["stage_status"][key] = status
    run_data["updated_at"] = _now_text()


def set_phase_status(state, run_id, phase_idx, status):
    """旧接口兼容：phase1 对应 stage1，phase2/3/4 对应 stage2。"""
    stage_idx = 1 if int(phase_idx) == 1 else 2
    set_stage_status(state, run_id, stage_idx, status)


def _to_workdir_relative(work_dir, path):
    if not path:
        return path
    if not os.path.isabs(path):
        return path
    base = os.path.abspath(work_dir)
    target = os.path.abspath(path)
    if target.startswith(base):
        return os.path.relpath(target, base)
    return target


def workdir_relative_path(work_dir, path):
    return _to_workdir_relative(work_dir, path)


def cache_artifact(work_dir, source_path, artifact_key):
    if not source_path:
        return None
    if artifact_key in NON_CACHED_ARTIFACT_KEYS:
        return None
    source_abs = source_path
    if not os.path.isabs(source_abs):
        source_abs = os.path.join(work_dir, source_abs)
    if not os.path.exists(source_abs):
        return None
    ext = os.path.splitext(source_abs)[1] or ".json"
    cache_name = ARTIFACT_CACHE_FILENAMES.get(artifact_key, f"{artifact_key}{ext}")
    cache_rel = os.path.join(ARTIFACT_DIR, cache_name)
    cache_abs = os.path.join(work_dir, cache_rel)
    os.makedirs(os.path.dirname(cache_abs), exist_ok=True)
    if os.path.normcase(os.path.abspath(source_abs)) == os.path.normcase(os.path.abspath(cache_abs)):
        return cache_rel
    shutil.copy2(source_abs, cache_abs)
    return cache_rel


def cleanup_legacy_json_duplicates(work_dir):
    if not work_dir or not os.path.isdir(work_dir):
        return
    artifact_dir = os.path.join(work_dir, ARTIFACT_DIR)
    for legacy_name, canonical_name in LEGACY_JSON_DUPLICATE_FILES.items():
        legacy_path = os.path.join(artifact_dir, legacy_name)
        canonical_path = os.path.join(artifact_dir, canonical_name)
        if os.path.exists(legacy_path) and os.path.exists(canonical_path):
            os.remove(legacy_path)


def cleanup_legacy_excel_duplicates(work_dir):
    if not work_dir or not os.path.isdir(work_dir):
        return
    for filename in LEGACY_EXCEL_DUPLICATE_FILES:
        for path in (
            os.path.join(work_dir, filename),
            os.path.join(work_dir, ARTIFACT_DIR, filename),
        ):
            if os.path.exists(path):
                os.remove(path)


def save_artifact(work_dir, state, run_id, artifact_key, artifact_path, mark_success=False):
    run_data = state.get("runs", {}).get(run_id)
    if not isinstance(run_data, dict):
        return
    rel_path = _to_workdir_relative(work_dir, artifact_path)
    if "artifacts" not in run_data or not isinstance(run_data["artifacts"], dict):
        run_data["artifacts"] = {}
    run_data["artifacts"][artifact_key] = rel_path or artifact_path
    run_data["updated_at"] = _now_text()
    if mark_success:
        state["last_success_artifacts"][artifact_key] = rel_path or artifact_path


def resolve_artifact_path(work_dir, state, run_data, artifact_key):
    candidates = []
    artifacts = run_data.get("artifacts", {}) if isinstance(run_data, dict) else {}
    if artifact_key in artifacts:
        candidates.append(artifacts[artifact_key])
    if artifact_key in state.get("last_success_artifacts", {}):
        candidates.append(state["last_success_artifacts"][artifact_key])
    for path in candidates:
        candidate_abs = path if os.path.isabs(path) else os.path.join(work_dir, path)
        if os.path.exists(candidate_abs):
            return candidate_abs
    return None
