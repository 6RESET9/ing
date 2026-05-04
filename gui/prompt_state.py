# -*- coding: utf-8 -*-
"""Prompt 页背景简介的草稿与运行时文件辅助函数。"""

import os


BACKGROUND_DRAFTS_KEY = "background_drafts"
RUNTIME_BACKGROUND_REL_PATH = os.path.join(".run_artifacts", "background_runtime.txt")


def _normalize_work_dir_key(work_dir):
    text = str(work_dir or "").strip()
    if not text:
        return ""
    return os.path.normcase(os.path.normpath(text))


def get_background_draft(config, work_dir):
    key = _normalize_work_dir_key(work_dir)
    if not key:
        return ""
    drafts = config.get(BACKGROUND_DRAFTS_KEY) or {}
    if not isinstance(drafts, dict):
        return ""
    return str(drafts.get(key, "") or "")


def set_background_draft(config, work_dir, text):
    key = _normalize_work_dir_key(work_dir)
    if not key:
        return
    drafts = dict(config.get(BACKGROUND_DRAFTS_KEY) or {})
    drafts[key] = str(text or "")
    config[BACKGROUND_DRAFTS_KEY] = drafts


def write_runtime_background(work_dir, text):
    runtime_path = os.path.join(work_dir, RUNTIME_BACKGROUND_REL_PATH)
    os.makedirs(os.path.dirname(runtime_path), exist_ok=True)
    with open(runtime_path, "w", encoding="utf-8") as file_obj:
        file_obj.write(str(text or ""))
    return RUNTIME_BACKGROUND_REL_PATH
