# -*- coding: utf-8 -*-
"""术语批量 AI 审查与一致性修正建议。"""

import argparse
import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from glossary import lock as glossary_lock
from glossary.core import (
    describe_translation_mismatch,
    flatten_completed_batches,
    merge_result_lists,
    normalize_fix_suggestions,
    normalize_review_item,
    normalize_text,
)
from glossary.helper import parse_output_detail
from review.api_client import (
    API_CALL_MAX_ATTEMPTS,
    DEFAULT_API_FORMAT,
    GEMINI_API_FORMAT,
    OPENAI_API_FORMAT,
    build_api_request,
    call_api,
    call_api_with_retry,
    extract_response_bundle,
    log,
    normalize_api_format,
    parse_json_response,
    split_inline_thoughts,
)
from review.trace import build_trace_writers, format_debug_trace_entry

REVIEW_POLICY_TEMPLATE = """你是韩中术语审查专家。请逐条审查术语。
批量审查时优先使用意译，不要混用音译；如已有稳定常用中译，可以保留常见译法。
审查流程（按顺序执行，不可跳过）：
第一步：判断"留or删"
问自己：这个词条是否为角色名、特定称谓、存在多种译法的身份/头衔（如사장、선배等）、作品设定或者对故事具有特定意义？
- 是 → 进入第二步
- 否 → 标记删除，不需要修正翻译
应删除的类型：
- 翻译完全无歧义、不存在多种译法的纯通用词（教室、厨房、校长、班主任、工厂）
- 通用代词（他、她、我、那家伙）
- 非名词（动词活用形、副词、感叹词）
- 纯数字或通用编号（第1卷、10班、一年级）
- 现实通用地名（美国、首尔、京畿道）——除非在作品中有特殊译法
- 重复词条（仅尊称后缀不同，如"金代理"与"金代理님"）
- 提取错误，例如：参考文本中的“이사를 다니면서”是韩语“이사搬家”的意思，误判为名词职务“이사理事”→删除“이사”
注意：即使原译有严重错误，如果该词本质是纯通用词，仍然删除。
错误示范：열성原译"劣性"有误 → 修正为"狂热" ✗
正确做法：열성 是形容词 → 直接删除 ✓
第二步：校验内容（仅对保留的词条）
 1. 角色性别校验
 2. 人名准确性（选字是否符合性别和时代背景）
 3. 翻译自然、准确，优先意译
 如Alpha、Beta、Omega等为固定中文译法，保留英文原文"""

CONSISTENCY_POLICY_TEMPLATE = """你是韩中术语一致性审查专家。根据给定的不一致问题和当前术语结果，
判断哪些条目确实需要修改。"""

SYSTEM_PROMPT = """只返回 JSON 数组。

输出数组中的每项必须包含：
recommended_translation, should_delete, deletion_reason, judgment_emoji, justification

关于 info/备注（输入里字段名为 info）：
- 如果输入条目的 info 包含“人物”或“角色”，该项还必须包含 recommended_info。
- recommended_info 只能是以下之一：
  - 男性人物 / 女性人物 / 未知性别人物
  - 男性角色 / 女性角色 / 未知性别角色
- “人物”类必须用“…人物”，“角色”类必须用“…角色”。
- 无法判断性别时填“未知性别人物”或“未知性别角色”。
- 如果输入条目的 info 不包含“人物”也不包含“角色”，不要输出 recommended_info（或输出空字符串）。

不要回填输入里已有字段，也不要输出数组以外的文字。"""

FIX_SUGGESTION_PROMPT = """只能返回 JSON 数组。
每项格式：
{
  "short_term": "短韩语术语",
  "long_term": "长韩语术语",
  "decision": "fix | no_change | manual",
  "reason": "一句话说明原因",
  "fixes": {
    "只写需要修改的韩语术语": ["建议新译文", "一句话说明原因"]
  }
}
必须为输入 pairs 中每一对 short_term / long_term 返回一项判断。
decision 只能是 fix、no_change、manual。
fix 表示需要自动修正，fixes 只写需要修改的韩语术语；不需要重复输出保持不变的术语。
no_change 表示该 pair 合理，不要输出 fixes。
manual 表示需要人工审查，可输出 fixes 作为建议。
不要输出数组以外的文字。"""

POLICY_KEY_BY_SECTION = {
    "review_api": "review_policy",
    "consistency_api": "consistency_policy",
}

DEFAULT_POLICY_BY_SECTION = {
    "review_api": REVIEW_POLICY_TEMPLATE,
    "consistency_api": CONSISTENCY_POLICY_TEMPLATE,
}

FIXED_PROMPT_BY_SECTION = {
    "review_api": SYSTEM_PROMPT,
    "consistency_api": FIX_SUGGESTION_PROMPT,
}

DEFAULT_REVIEW_TRACE_TEXT = "_review_debug_trace.txt"
DEFAULT_CONSISTENCY_TRACE_TEXT = "_consistency_debug_trace.txt"
REVIEW_BATCH_MAX_ATTEMPTS = 3


def ensure_parent_dir(path):
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)


def build_system_prompt(fixed_prompt, policy_text=""):
    policy_text = str(policy_text or "").strip()
    fixed_prompt = str(fixed_prompt or "").strip()
    if not policy_text:
        return fixed_prompt
    if not fixed_prompt:
        return policy_text
    return f"{policy_text}\n\n{fixed_prompt}"


def normalize_policy_text(section_name, policy_text):
    default_policy = DEFAULT_POLICY_BY_SECTION.get(section_name, "").strip()
    policy_text = str(policy_text or "").strip()
    if not policy_text:
        return default_policy

    if section_name == "review_api":
        # 兼容两类输入：
        # 1) 一段很短的补充策略（需要拼到默认模板后）
        # 2) 一整份完整策略（直接使用，不要重复拼接）
        looks_like_full_policy = (
            "审查标准按优先级排序" in policy_text
            or "审查流程" in policy_text
            or "第一步" in policy_text
            or "留or删" in policy_text
            or len(policy_text) >= 200
        )
        if looks_like_full_policy:
            return policy_text
        return f"{default_policy}\n\n{policy_text}".strip()

    if section_name == "consistency_api":
        if "一致性审查专家" not in policy_text and "不一致问题" not in policy_text:
            return f"{default_policy}\n\n{policy_text}".strip()
        return policy_text

    return policy_text


def parse_truthy(value) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    return False


def load_config(config_path, section_name="review_api"):
    with open(config_path, "r", encoding="utf-8") as file_obj:
        raw_config = json.load(file_obj)

    section_config = raw_config.get(section_name)
    if isinstance(section_config, dict):
        config = dict(section_config)
    else:
        config = {
            "api_key": raw_config.get("api_key", ""),
            "api_key_env": raw_config.get("api_key_env", ""),
            "base_url": raw_config.get("base_url", ""),
            "model": raw_config.get("model", ""),
        }

    for shared_key in ("MAX_WORKERS", "BATCH_SIZE", "API_TIMEOUT", "default_directory"):
        if shared_key in raw_config and shared_key not in config:
            config[shared_key] = raw_config[shared_key]
    for shared_key in ("max_workers", "batch_size", "api_timeout"):
        if shared_key in raw_config and shared_key not in config:
            config[shared_key] = raw_config[shared_key]

    trace_key_by_section = {
        "review_api": "review_debug_trace",
        "consistency_api": "consistency_debug_trace",
    }
    text_trace_key_by_section = {
        "review_api": "review_debug_text_trace",
        "consistency_api": "consistency_debug_text_trace",
    }

    debug_enabled = parse_truthy(config.get("enable_debug_traces")) or parse_truthy(
        raw_config.get("enable_debug_traces")
    )
    if debug_enabled:
        trace_key = trace_key_by_section.get(section_name, "debug_trace")
        config["debug_trace"] = str(
            config.get("debug_trace")
            or raw_config.get(trace_key)
            or raw_config.get("debug_trace")
            or ""
        ).strip()
        text_trace_key = text_trace_key_by_section.get(section_name, "debug_text_trace")
        config["debug_text_trace"] = str(
            config.get("debug_text_trace")
            or raw_config.get(text_trace_key)
            or raw_config.get("debug_text_trace")
            or ""
        ).strip()
    else:
        # 默认关闭调试追踪文件输出，避免在工作目录生成 *_debug* 文件。
        config["debug_trace"] = ""
        config["debug_text_trace"] = ""

    config["api_format"] = normalize_api_format(
        config.get("api_format") or raw_config.get("api_format", ""),
        config.get("base_url", ""),
    )

    policy_key = POLICY_KEY_BY_SECTION.get(section_name)
    if policy_key:
        raw_policy = raw_config.get(policy_key, config.get("policy", ""))
        config["policy"] = normalize_policy_text(section_name, raw_policy)
    else:
        config["policy"] = str(config.get("policy", "")).strip()
    config["system_prompt"] = FIXED_PROMPT_BY_SECTION.get(section_name, SYSTEM_PROMPT)

    api_key = str(config.get("api_key", "")).strip()
    api_key_env = str(config.get("api_key_env", "")).strip()
    if not api_key and api_key_env:
        api_key = os.getenv(api_key_env, "").strip()
    config["api_key"] = api_key

    for key in ("base_url", "model", "api_key"):
        if not str(config.get(key, "")).strip():
            raise ValueError(f"配置缺少字段: {key}")
    return config


def build_review_prompt(batch, novel_background):
    entries = []
    for entry in batch:
        info_text = str(entry.get("category", "") or "").strip()
        info_type = ""
        if "角色" in info_text:
            info_type = "角色"
        elif "人物" in info_text:
            info_type = "人物"

        entries.append(
            {
                "korean_term": entry["korean_term"],
                "chinese_translation": entry["chinese_translation"],
                "info": info_text,
                "info_type": info_type,
                "is_character": entry["is_character"],
                "context": entry["context"][:500],
            }
        )

    return (
        f"作品背景设定（仅供理解语境）:\n{novel_background[:1000]}\n\n"
        f"待审查术语（共 {len(batch)} 条）:\n"
        f"{json.dumps(entries, ensure_ascii=False, indent=2)}"
    )


INFO_REPAIR_PROMPT = """只返回 JSON 数组。
输出数组中的每项必须包含：korean_term, recommended_info
recommended_info 只能是以下之一：
男性人物 / 女性人物 / 未知性别人物 / 男性角色 / 女性角色 / 未知性别角色
无法判断性别时，填未知性别人物/未知性别角色（与输入的 info_type 一致）。
不要输出数组以外的文字。"""


def _extract_recommended_info(model_item):
    if not isinstance(model_item, dict):
        return ""
    return str(
        model_item.get("recommended_info") or model_item.get("recommended_category") or ""
    ).strip()


def _looks_like_gendered_info(text):
    value = str(text or "").strip()
    if not value:
        return False
    return any(token in value for token in ("男", "女", "未知", "不明", "无法判断", "不确定"))


def _requires_gendered_info(source_entry):
    info_text = str(source_entry.get("category") or "").strip()
    return ("人物" in info_text) or ("角色" in info_text)


def build_info_repair_prompt(entries, novel_background):
    payload = []
    for entry in entries or []:
        info_text = str(entry.get("category") or "").strip()
        info_type = "角色" if "角色" in info_text else "人物"
        payload.append(
            {
                "korean_term": entry.get("korean_term", ""),
                "chinese_translation": entry.get("chinese_translation", ""),
                "info": info_text,
                "info_type": info_type,
                "context": str(entry.get("context") or "")[:500],
            }
        )

    return (
        f"作品背景设定（仅供理解语境）:\n{novel_background[:800]}\n\n"
        f"需要补全/校正人物或角色 info 的条目:\n"
        f"{json.dumps(payload, ensure_ascii=False, indent=2)}"
    )


def maybe_repair_missing_recommended_info(
    config,
    batch,
    raw_results,
    novel_background,
    trace_writer=None,
):
    if not isinstance(raw_results, list) or not raw_results:
        return raw_results

    missing_indices = []
    for idx, (source_entry, model_item) in enumerate(zip(batch, raw_results)):
        if not _requires_gendered_info(source_entry):
            continue
        recommended_info = _extract_recommended_info(model_item)
        if not _looks_like_gendered_info(recommended_info):
            missing_indices.append(idx)

    if not missing_indices:
        return raw_results

    repair_entries = [batch[idx] for idx in missing_indices]
    messages = [
        {"role": "system", "content": INFO_REPAIR_PROMPT},
        {
            "role": "user",
            "content": build_info_repair_prompt(repair_entries, novel_background),
        },
    ]
    response_bundle = call_api_with_retry(config, messages)
    parsed = parse_json_response(response_bundle["content"])

    info_map = {}
    if isinstance(parsed, list):
        for item in parsed:
            if not isinstance(item, dict):
                continue
            term = str(item.get("korean_term") or "").strip()
            recommended = str(item.get("recommended_info") or "").strip()
            if term and recommended:
                info_map[term] = recommended

    for idx in missing_indices:
        if not isinstance(raw_results[idx], dict):
            continue
        term = str(batch[idx].get("korean_term") or "").strip()
        if term and term in info_map:
            raw_results[idx]["recommended_info"] = info_map[term]

    if trace_writer:
        trace_writer.write(
            {
                "stage": "review",
                "event": "info_repair",
                "missing_count": len(missing_indices),
                "terms": [batch[idx].get("korean_term", "") for idx in missing_indices],
                "messages": messages,
                "raw_response": response_bundle.get(
                    "raw_content", response_bundle.get("content", "")
                ),
                "thoughts": response_bundle.get("thoughts", ""),
                "parsed_response": parsed,
            }
        )

    return raw_results


def normalize_batch_results(batch, raw_results):
    if not isinstance(raw_results, list):
        raise ValueError(f"返回结果不是列表: {type(raw_results)}")
    if len(raw_results) != len(batch):
        raise ValueError(f"数量不匹配: 期望 {len(batch)}，实际 {len(raw_results)}")
    return [
        normalize_review_item(model_item, source_entry)
        for source_entry, model_item in zip(batch, raw_results)
    ]


def review_batch(
    batch,
    start_index,
    novel_background,
    config,
    batch_index,
    total_batches,
    max_attempts=REVIEW_BATCH_MAX_ATTEMPTS,
    trace_writer=None,
):
    messages = [
        {
            "role": "system",
            "content": build_system_prompt(
                config.get("system_prompt", SYSTEM_PROMPT), config.get("policy", "")
            ),
        },
        {"role": "user", "content": build_review_prompt(batch, novel_background)},
    ]

    for attempt in range(max_attempts):
        try:
            response_bundle = call_api_with_retry(config, messages)
            raw_results = parse_json_response(response_bundle["content"])
            if isinstance(raw_results, list) and len(raw_results) == len(batch):
                raw_results = maybe_repair_missing_recommended_info(
                    config,
                    batch,
                    raw_results,
                    novel_background,
                    trace_writer=trace_writer,
                )
            normalized_results = normalize_batch_results(batch, raw_results)
            if trace_writer:
                trace_writer.write(
                    {
                        "stage": "review",
                        "event": "batch_success",
                        "batch_index": batch_index,
                        "total_batches": total_batches,
                        "start_index": start_index,
                        "attempt": attempt + 1,
                        "terms": [entry.get("korean_term", "") for entry in batch],
                        "messages": messages,
                        "raw_response": response_bundle.get("raw_content", response_bundle["content"]),
                        "thoughts": response_bundle.get("thoughts", ""),
                        "parsed_response": raw_results,
                        "normalized_results": normalized_results,
                    }
                )
            log(f"批次 {batch_index + 1}/{total_batches} 完成 ({len(normalized_results)} 条)")
            return [(start_index, normalized_results)], []
        except Exception as error:
            if trace_writer:
                trace_writer.write(
                    {
                        "stage": "review",
                        "event": "batch_error",
                        "batch_index": batch_index,
                        "total_batches": total_batches,
                        "start_index": start_index,
                        "attempt": attempt + 1,
                        "terms": [entry.get("korean_term", "") for entry in batch],
                        "messages": messages,
                        "error": str(error),
                    }
                )
            if attempt < max_attempts - 1:
                log(f"批次 {batch_index + 1} 失败，准备重试: {str(error)[:120]}", "WARN")
                time.sleep(2**attempt)
                continue
            log(f"批次 {batch_index + 1} 最终失败: {str(error)[:120]}", "ERROR")
            return [], list(batch)


def build_issue_payload(issues, review_results):
    review_map = {item["korean_term"]: item for item in review_results}
    payload = []
    for issue in issues:
        short_entry = review_map.get(issue["short_term"], {})
        long_entry = review_map.get(issue["long_term"], {})
        payload.append(
            {
                **issue,
                "short_entry": short_entry,
                "long_entry": long_entry,
                "short_context": short_entry.get("context_excerpt", ""),
                "long_context": long_entry.get("context_excerpt", ""),
            }
        )
    return payload


def _review_entry_map(review_results):
    return {
        normalize_text(item.get("korean_term")): item
        for item in review_results or []
        if isinstance(item, dict) and normalize_text(item.get("korean_term"))
    }


def build_consistency_clusters(issues, review_results):
    """Group pair issues that share Korean terms into review clusters."""
    if not issues:
        return []

    parent = {}

    def find(term):
        parent.setdefault(term, term)
        if parent[term] != term:
            parent[term] = find(parent[term])
        return parent[term]

    def union(left, right):
        left_root = find(left)
        right_root = find(right)
        if left_root != right_root:
            parent[right_root] = left_root

    normalized_issues = []
    for issue in issues:
        short_term = normalize_text(issue.get("short_term"))
        long_term = normalize_text(issue.get("long_term"))
        if not short_term or not long_term:
            continue
        union(short_term, long_term)
        normalized = dict(issue)
        normalized["short_term"] = short_term
        normalized["long_term"] = long_term
        normalized_issues.append(normalized)

    grouped = {}
    for issue in normalized_issues:
        root = find(issue["short_term"])
        grouped.setdefault(root, {"terms": set(), "pairs": []})
        grouped[root]["terms"].update([issue["short_term"], issue["long_term"]])
        grouped[root]["pairs"].append(issue)

    review_map = _review_entry_map(review_results)
    clusters = []
    for group in grouped.values():
        group_terms = sorted(group["terms"])
        entries = {term: review_map.get(term, {}) for term in group_terms}
        clusters.append(
            {
                "group_terms": group_terms,
                "entries": entries,
                "pairs": group["pairs"],
            }
        )
    return clusters


def extract_fix_suggestion_items(raw_items):
    """兼容 LLM 返回的多种 JSON 结构，提取修正建议数组。"""
    if raw_items is None:
        return []
    if isinstance(raw_items, list):
        return raw_items
    if isinstance(raw_items, dict):
        for key in ("fixes", "items", "results", "suggestions", "data", "result"):
            value = raw_items.get(key)
            if isinstance(value, list):
                return value
        list_values = [value for value in raw_items.values() if isinstance(value, list)]
        if len(list_values) == 1:
            return list_values[0]
    raise ValueError(f"修正建议返回格式异常: {type(raw_items).__name__}")


def extract_consistency_decision_items(raw_items):
    """Extract pair decision objects from LLM response."""
    if isinstance(raw_items, dict):
        for key in ("decisions", "pairs"):
            value = raw_items.get(key)
            if isinstance(value, list):
                return value
    items = extract_fix_suggestion_items(raw_items)
    if len(items) == 1 and isinstance(items[0], dict):
        pairs = items[0].get("pairs")
        if isinstance(pairs, list):
            return pairs
    return items


def _translation_after_fixes(term, review_map, suggestions):
    item = review_map.get(term) or {}
    if term in suggestions:
        return normalize_text(suggestions[term][0])
    return normalize_text(
        item.get("recommended_translation") or item.get("original_translation")
    )


def _fix_detail(term, suggestions, review_map, reject_reason):
    item = review_map.get(term) or {}
    fix = suggestions.get(term) or ["", ""]
    return {
        "korean_term": term,
        "previous_translation": normalize_text(
            item.get("recommended_translation") or item.get("original_translation")
        ),
        "recommended_translation": normalize_text(fix[0]),
        "reason": f"{reject_reason}: {normalize_text(fix[1])}",
    }


def _normalize_decision_fixes(raw_fixes):
    fixes = {}
    if not isinstance(raw_fixes, dict):
        return fixes
    for term, payload in raw_fixes.items():
        korean_term = normalize_text(term)
        if not korean_term:
            continue
        if isinstance(payload, (list, tuple)):
            translation = normalize_text(payload[0]) if len(payload) > 0 else ""
            reason = normalize_text(payload[1]) if len(payload) > 1 else "AI 建议统一译名"
        elif isinstance(payload, dict):
            translation = normalize_text(
                payload.get("recommended_translation") or payload.get("translation")
            )
            reason = normalize_text(payload.get("reason")) or "AI 建议统一译名"
        else:
            translation = normalize_text(payload)
            reason = "AI 建议统一译名"
        if translation:
            fixes[korean_term] = [translation, reason]
    return fixes


def normalize_consistency_decisions(raw_items, issues, review_results):
    """Normalize AI pair decisions into a stable structure."""
    issue_keys = {
        (normalize_text(issue.get("short_term")), normalize_text(issue.get("long_term")))
        for issue in issues or []
    }
    review_map = _review_entry_map(review_results)
    decisions = []
    for raw_item in raw_items or []:
        if not isinstance(raw_item, dict):
            continue
        short_term = normalize_text(raw_item.get("short_term"))
        long_term = normalize_text(raw_item.get("long_term"))
        decision = normalize_text(raw_item.get("decision")).lower()
        reason = normalize_text(raw_item.get("reason"))
        if decision not in {"fix", "no_change", "manual"}:
            decision = "manual"
            reason = reason or "AI 未给出有效判断"
        if (short_term, long_term) not in issue_keys:
            continue
        decisions.append(
            {
                "short_term": short_term,
                "short_translation": normalize_text(
                    review_map.get(short_term, {}).get("recommended_translation")
                    or review_map.get(short_term, {}).get("original_translation")
                ),
                "long_term": long_term,
                "long_translation": normalize_text(
                    review_map.get(long_term, {}).get("recommended_translation")
                    or review_map.get(long_term, {}).get("original_translation")
                ),
                "decision": decision,
                "reason": reason,
                "fixes": _normalize_decision_fixes(raw_item.get("fixes")),
            }
        )
    return decisions


def _manual_item_from_decision(decision, reason):
    pair = f"{decision.get('short_term')} / {decision.get('long_term')}"
    group_terms = decision.get("group_terms") or [
        term for term in (decision.get("short_term"), decision.get("long_term")) if term
    ]
    return {
        "korean_term": pair,
        "term_group": ", ".join(group_terms),
        "group_terms": group_terms,
        "pair": pair,
        "previous_translation": (
            f"{decision.get('short_translation')} / {decision.get('long_translation')}"
        ),
        "recommended_translation": _format_decision_fixes(decision.get("fixes")),
        "reason": reason,
        "short_term": decision.get("short_term", ""),
        "long_term": decision.get("long_term", ""),
        "decision": decision.get("decision", ""),
        "pair_reason": decision.get("reason", ""),
        "pair_decisions": [decision],
    }


def _format_decision_fixes(fixes):
    parts = []
    for term, payload in (fixes or {}).items():
        translation = payload[0] if isinstance(payload, (list, tuple)) and payload else payload
        if translation:
            parts.append(f"{term}: {translation}")
    return " / ".join(parts) or "需要人工审查"


def _manual_item_from_rejected_decision(decision, rejected_items):
    reasons = [
        normalize_text(item.get("reason"))
        for item in rejected_items or []
        if isinstance(item, dict) and normalize_text(item.get("reason"))
    ]
    reason = "；".join(dict.fromkeys(reasons)) or decision.get("reason", "")
    return _manual_item_from_decision(decision, reason)


def _pair_mismatch_reason(decision, short_translation, long_translation):
    short_term = decision.get("short_term", "")
    long_term = decision.get("long_term", "")
    detail = describe_translation_mismatch(short_translation, long_translation)
    if detail:
        detail = f"；{detail}"
    return (
        "自动修正后仍不满足子串检查："
        f"短词 {short_term} = {short_translation}；"
        f"长词 {long_term} = {long_translation}{detail}"
    )


def _pair_decision_fix_result(fixes, review_results, decision):
    result = {"accepted": {}, "rejected": []}
    pair_terms = [decision.get("short_term"), decision.get("long_term")]
    pair_fixes = {term: fixes[term] for term in pair_terms if term in fixes}
    if not pair_fixes:
        result["rejected"].append(_manual_item_from_decision(decision, "fix 判断缺少当前 pair 修正"))
        return result

    review_map = _review_entry_map(review_results)
    short_term = decision.get("short_term")
    long_term = decision.get("long_term")
    short_translation = _translation_after_fixes(short_term, review_map, pair_fixes)
    long_translation = _translation_after_fixes(long_term, review_map, pair_fixes)
    if short_translation and long_translation and short_translation in long_translation:
        result["accepted"].update(pair_fixes)
        return result

    reason = _pair_mismatch_reason(decision, short_translation, long_translation)
    result["rejected"].append(_manual_item_from_decision(decision, reason))
    return result


def _fix_translation(fix):
    if isinstance(fix, (list, tuple)):
        return normalize_text(fix[0]) if fix else ""
    return normalize_text(fix)


def _manual_item_from_fix_conflict(decision, term, fix):
    item = dict(decision)
    item["fixes"] = {term: fix}
    return _manual_item_from_decision(item, "同一术语出现不同修正建议")


def _merge_pair_fixes(accepted, sources, conflicted_terms, manual_items, decision, fixes):
    for term, fix in fixes.items():
        if term in conflicted_terms:
            manual_items.append(_manual_item_from_fix_conflict(decision, term, fix))
            continue
        if term in accepted and _fix_translation(accepted[term]) != _fix_translation(fix):
            conflicted_terms.add(term)
            previous_fix = accepted.pop(term)
            previous_decision = sources.pop(term)
            manual_items.append(
                _manual_item_from_fix_conflict(previous_decision, term, previous_fix)
            )
            manual_items.append(_manual_item_from_fix_conflict(decision, term, fix))
            continue
        accepted[term] = fix
        sources[term] = decision


def _cluster_terms_by_pair(clusters):
    mapping = {}
    for cluster in clusters or []:
        group_terms = list(cluster.get("group_terms") or [])
        for pair in cluster.get("pairs") or []:
            key = (normalize_text(pair.get("short_term")), normalize_text(pair.get("long_term")))
            mapping[key] = group_terms
    return mapping


def _attach_group_terms(decisions, clusters):
    group_map = _cluster_terms_by_pair(clusters)
    enriched = []
    for decision in decisions or []:
        item = dict(decision)
        key = (item.get("short_term", ""), item.get("long_term", ""))
        item["group_terms"] = group_map.get(key, item.get("group_terms") or [])
        enriched.append(item)
    return enriched


def _issue_key(issue):
    return (normalize_text(issue.get("short_term")), normalize_text(issue.get("long_term")))


def _missing_manual_decisions(decisions, issues, reason):
    existing = {(item.get("short_term"), item.get("long_term")) for item in decisions or []}
    missing = []
    for issue in issues or []:
        short_term, long_term = _issue_key(issue)
        if not short_term or not long_term or (short_term, long_term) in existing:
            continue
        missing.append(
            {
                "short_term": short_term,
                "short_translation": normalize_text(issue.get("short_translation")),
                "long_term": long_term,
                "long_translation": normalize_text(issue.get("long_translation")),
                "decision": "manual",
                "reason": reason,
                "fixes": {},
            }
        )
    return missing


def _build_consistency_messages(config, novel_background, payload):
    return [
        {
            "role": "system",
            "content": build_system_prompt(
                config.get("system_prompt", FIX_SUGGESTION_PROMPT),
                config.get("policy", ""),
            ),
        },
        {
            "role": "user",
            "content": (
                f"作品背景设定（仅供参考）:\n{novel_background[:1000]}\n\n"
                "entries 是本组术语的当前审查结果，pairs 是必须逐对判断的问题。\n\n"
                f"待判断的一致性分组:\n{json.dumps(payload, ensure_ascii=False, indent=2)}"
            ),
        },
    ]


def _flatten_cluster_pairs(clusters):
    pairs = []
    for cluster in clusters or []:
        pairs.extend(cluster.get("pairs") or [])
    return pairs


def _record_consistency_error(trace_writer, offset, payload, messages, raw_items, response_bundle):
    if not trace_writer:
        return
    trace_writer.write(
        {
            "stage": "consistency",
            "event": "batch_error",
            "offset": offset,
            "batch_size": len(payload),
            "cluster_payload": payload,
            "messages": messages,
            "raw_response": response_bundle.get("raw_content", response_bundle["content"]),
            "thoughts": response_bundle.get("thoughts", ""),
            "parsed_response": raw_items,
            "error": "pair decision 返回格式异常",
        }
    )


def _record_consistency_success(trace_writer, offset, payload, messages, response_bundle, raw_items, summary):
    if not trace_writer:
        return
    trace_writer.write(
        {
            "stage": "consistency",
            "event": "batch_success",
            "offset": offset,
            "batch_size": len(payload),
            "cluster_payload": payload,
            "messages": messages,
            "raw_response": response_bundle.get("raw_content", response_bundle["content"]),
            "thoughts": response_bundle.get("thoughts", ""),
            "parsed_response": raw_items,
            "decisions": summary["decisions"],
            "filtered_suggestions": summary["fixes"],
            "manual_review_items": summary["manual_review_items"],
        }
    )


def _summarize_decision_batch(raw_items, issue_batch, review_results, cluster_batch):
    decision_items = extract_consistency_decision_items(raw_items)
    decisions = normalize_consistency_decisions(decision_items, issue_batch, review_results)
    decisions.extend(_missing_manual_decisions(decisions, issue_batch, "AI 未返回该 pair 判断"))
    decisions = _attach_group_terms(decisions, cluster_batch)
    return summarize_consistency_decisions(decisions, review_results)


def _trace_writer_from_config(config):
    if not (config.get("debug_trace") or config.get("debug_text_trace")):
        return None
    return build_trace_writers(config.get("debug_trace"), config.get("debug_text_trace"))


def _progress(progress_callback, current, total):
    if progress_callback:
        progress_callback(min(current, total), total)


def _empty_decision_result():
    return {
        "fixes": {},
        "manual_review_items": [],
        "decisions": [],
    }


def summarize_consistency_decisions(decisions, review_results):
    """Build fixes and manual review items from pair decisions."""
    accepted_fixes = {}
    accepted_sources = {}
    conflicted_terms = set()
    manual_items = []
    for decision in decisions or []:
        if decision.get("decision") == "no_change":
            continue
        if decision.get("decision") == "manual":
            manual_items.append(_manual_item_from_decision(decision, decision.get("reason", "")))
            continue
        fixes = decision.get("fixes") or {}
        if not fixes:
            manual_items.append(_manual_item_from_decision(decision, "fix 判断缺少修正明细"))
            continue
        filter_result = _pair_decision_fix_result(fixes, review_results, decision)
        _merge_pair_fixes(
            accepted_fixes,
            accepted_sources,
            conflicted_terms,
            manual_items,
            decision,
            filter_result["accepted"],
        )
        if filter_result["rejected"]:
            manual_items.extend(filter_result["rejected"])
    return {
        "fixes": accepted_fixes,
        "manual_review_items": manual_items,
        "decisions": decisions or [],
    }


def filter_legacy_consistency_fix_suggestions(suggestions, review_results, issues):
    """Return safe legacy fixes plus rejected AI suggestions for manual review."""
    result = {"accepted": dict(suggestions or {}), "rejected": []}
    if not suggestions or not issues:
        return result

    review_map = {normalize_text(item.get("korean_term")): item for item in review_results}
    for issue in issues:
        short_term = normalize_text(issue.get("short_term"))
        long_term = normalize_text(issue.get("long_term"))
        touched_terms = [term for term in (short_term, long_term) if term in result["accepted"]]
        if not touched_terms:
            continue

        required_terms = [term for term in (short_term, long_term) if term]
        if any(term not in result["accepted"] for term in required_terms):
            reject_reason = "未给出整组一致方案"
            for term in touched_terms:
                result["rejected"].append(
                    _fix_detail(term, suggestions, review_map, reject_reason)
                )
                result["accepted"].pop(term, None)
            log(f"跳过未给出整组方案的一致性修正: {short_term} / {long_term}", "WARN")
            continue

        short_translation = _translation_after_fixes(short_term, review_map, result["accepted"])
        long_translation = _translation_after_fixes(long_term, review_map, result["accepted"])
        if short_translation and long_translation and short_translation in long_translation:
            continue

        reject_reason = "整组修正后仍不一致"
        for term in touched_terms:
            result["rejected"].append(
                _fix_detail(term, suggestions, review_map, reject_reason)
            )
            result["accepted"].pop(term, None)
        log(f"跳过互相矛盾的一致性修正: {short_term} / {long_term}", "WARN")
    return result


def filter_legacy_conflicting_fix_suggestions(suggestions, review_results, issues):
    """Keep only complete legacy pair suggestions that resolve their issue."""
    return filter_legacy_consistency_fix_suggestions(
        suggestions, review_results, issues
    )["accepted"]


def filter_consistency_fix_suggestions(suggestions, review_results, issues):
    """Compatibility wrapper for old callers."""
    return filter_legacy_consistency_fix_suggestions(suggestions, review_results, issues)


def filter_conflicting_fix_suggestions(suggestions, review_results, issues):
    """Compatibility wrapper for old callers."""
    return filter_legacy_conflicting_fix_suggestions(suggestions, review_results, issues)


def apply_fix_suggestions_to_review_results(review_results, suggestions):
    updated = []
    for item in review_results:
        new_item = dict(item)
        term = normalize_text(new_item.get("korean_term"))
        fix = suggestions.get(term)
        if fix:
            recommended_translation = normalize_text(fix[0]) if isinstance(fix, (list, tuple)) else normalize_text(fix)
            if recommended_translation:
                new_item["recommended_translation"] = recommended_translation
        updated.append(new_item)
    return updated


def suggest_consistency_fixes(config, review_results, issues, novel_background, batch_size=20, progress_callback=None):
    if not issues:
        return _empty_decision_result()

    trace_writer = _trace_writer_from_config(config)
    result = _empty_decision_result()
    clusters = build_consistency_clusters(issues, review_results)
    total_clusters = len(clusters)
    for offset in range(0, total_clusters, batch_size):
        cluster_batch = clusters[offset : offset + batch_size]
        issue_batch = _flatten_cluster_pairs(cluster_batch)
        messages = _build_consistency_messages(config, novel_background, cluster_batch)
        response_bundle = call_api_with_retry(config, messages)
        raw_items = parse_json_response(response_bundle["content"])
        try:
            summary = _summarize_decision_batch(
                raw_items, issue_batch, review_results, cluster_batch
            )
        except ValueError:
            compact = " ".join(str(response_bundle["content"] or "").split())[:180]
            log(f"LLM pair decision 格式异常，转入人工审查: {compact}", "WARN")
            decisions = _missing_manual_decisions([], issue_batch, "AI 返回格式异常")
            decisions = _attach_group_terms(decisions, cluster_batch)
            summary = summarize_consistency_decisions(decisions, review_results)
            _record_consistency_error(
                trace_writer, offset, cluster_batch, messages, raw_items, response_bundle
            )
            result["manual_review_items"].extend(summary["manual_review_items"])
            result["decisions"].extend(summary["decisions"])
            _progress(progress_callback, offset + batch_size, total_clusters)
            continue
        result["fixes"].update(summary["fixes"])
        result["manual_review_items"].extend(summary["manual_review_items"])
        result["decisions"].extend(summary["decisions"])
        _record_consistency_success(
            trace_writer, offset, cluster_batch, messages, response_bundle, raw_items, summary
        )
        _progress(progress_callback, offset + batch_size, total_clusters)
    return result


def parse_review_args(argv):
    parser = argparse.ArgumentParser(description="术语批量 AI 审查")
    parser.add_argument("--config", required=True)
    parser.add_argument("--detail")
    parser.add_argument("--retry-failed")
    parser.add_argument("--background", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--base-results")
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--lock-file", default=".glossary_review.lock")
    args = parser.parse_args(argv)
    if not args.detail and not args.retry_failed:
        parser.error("必须提供 --detail 或 --retry-failed")
    return args


def parse_suggest_args(argv):
    parser = argparse.ArgumentParser(description="生成一致性修正建议")
    parser.add_argument("--config", required=True)
    parser.add_argument("--issues", required=True)
    parser.add_argument("--review-results", required=True)
    parser.add_argument("--background", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--decisions-output", default="consistency_decisions.json")
    return parser.parse_args(argv)


def resolve_base_results_path(args):
    base_results = getattr(args, "base_results", None)
    if base_results:
        return base_results
    if getattr(args, "retry_failed", None) and os.path.exists(args.output):
        log(
            f"检测到重跑模式，自动使用现有输出作为基底合并: {args.output}",
            "INFO",
        )
        return args.output
    return None


def run_review(args, progress_callback=None, cancel_event=None):
    config = load_config(args.config, "review_api")
    batch_size = int(config.get("batch_size", config.get("BATCH_SIZE", 10)))
    max_workers = int(config.get("max_workers", config.get("MAX_WORKERS", 5)))
    base_results_path = resolve_base_results_path(args)
    trace_writer = None
    if config.get("debug_trace") or config.get("debug_text_trace"):
        trace_writer = build_trace_writers(
            config.get("debug_trace"), config.get("debug_text_trace")
        )
    if trace_writer:
        trace_writer.write(
            {
                "stage": "review",
                "event": "run_start",
                "config": {
                    "model": config.get("model"),
                    "base_url": config.get("base_url"),
                    "batch_size": batch_size,
                    "max_workers": max_workers,
                },
            }
        )

    with open(args.background, "r", encoding="utf-8") as file_obj:
        novel_background = file_obj.read()

    pending_entries_path = getattr(args, "pending_entries", None)
    if pending_entries_path:
        with open(pending_entries_path, "r", encoding="utf-8") as file_obj:
            entries = json.load(file_obj)
        if args.limit:
            entries = entries[: args.limit]
    elif args.retry_failed:
        with open(args.retry_failed, "r", encoding="utf-8") as file_obj:
            entries = json.load(file_obj)
        if args.limit:
            entries = entries[: args.limit]
    else:
        entries = parse_output_detail(args.detail, limit=args.limit, offset=args.offset)

    if not entries:
        print(json.dumps({"total": 0, "reviewed": 0, "failed": 0}, ensure_ascii=False))
        return

    indexed_batches = []
    for start in range(0, len(entries), batch_size):
        indexed_batches.append((start, entries[start : start + batch_size]))

    completed_batches = []
    all_failed = []
    processed_batch_count = 0
    pending_batch_indices = set(range(len(indexed_batches)))
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {
            executor.submit(
                review_batch,
                batch,
                start_index,
                novel_background,
                config,
                batch_index,
                len(indexed_batches),
                trace_writer=trace_writer,
            ): batch_index
            for batch_index, (start_index, batch) in enumerate(indexed_batches)
        }
        for future in as_completed(futures):
            if cancel_event and cancel_event.is_set():
                executor.shutdown(wait=False, cancel_futures=True)
                completed_batches.sort(key=lambda item: item[0])
                all_results = [item for _, batch in completed_batches for item in batch]
                if base_results_path:
                    with open(base_results_path, "r", encoding="utf-8") as file_obj:
                        base_results = json.load(file_obj)
                    all_results = merge_result_lists(base_results, all_results)
                ensure_parent_dir(args.output)
                with open(args.output, "w", encoding="utf-8") as file_obj:
                    json.dump(all_results, file_obj, ensure_ascii=False, indent=2)

                pending_entries = []
                for batch_index in sorted(pending_batch_indices):
                    pending_entries.extend(indexed_batches[batch_index][1])
                pending_path = os.path.join(os.path.dirname(args.output) or ".", "_pending_entries.json")
                ensure_parent_dir(pending_path)
                with open(pending_path, "w", encoding="utf-8") as file_obj:
                    json.dump(pending_entries, file_obj, ensure_ascii=False, indent=2)

                if all_failed:
                    failed_path = os.path.join(
                        os.path.dirname(args.output) or ".",
                        "_failed_entries.json",
                    )
                    ensure_parent_dir(failed_path)
                    with open(failed_path, "w", encoding="utf-8") as file_obj:
                        json.dump(all_failed, file_obj, ensure_ascii=False, indent=2)
                log("用户取消任务", "WARN")
                print(
                    json.dumps(
                        {
                            "total": len(entries),
                            "reviewed": len(all_results),
                            "failed": len(all_failed),
                            "pending": len(pending_entries),
                            "output": args.output,
                            "pending_output": "_pending_entries.json",
                            "failed_output": "_failed_entries.json" if all_failed else None,
                            "cancelled": True,
                        },
                        ensure_ascii=False,
                    )
                )
                return
            batch_results, batch_failed = future.result()
            batch_index = futures[future]
            if batch_index in pending_batch_indices:
                pending_batch_indices.remove(batch_index)
            processed_batch_count += 1
            completed_batches.extend(batch_results)
            all_failed.extend(batch_failed)
            if progress_callback:
                progress_callback(processed_batch_count, len(indexed_batches))

    if all_failed:
        completed_batches.sort(key=lambda item: item[0])
        all_results = [item for _, batch in completed_batches for item in batch]
    else:
        all_results = flatten_completed_batches(completed_batches, len(entries))

    if base_results_path:
        with open(base_results_path, "r", encoding="utf-8") as file_obj:
            base_results = json.load(file_obj)
        all_results = merge_result_lists(base_results, all_results)

    ensure_parent_dir(args.output)
    with open(args.output, "w", encoding="utf-8") as file_obj:
        json.dump(all_results, file_obj, ensure_ascii=False, indent=2)

    pending_path = os.path.join(os.path.dirname(args.output) or ".", "_pending_entries.json")
    if os.path.exists(pending_path):
        os.remove(pending_path)

    if all_failed:
        failed_path = os.path.join(os.path.dirname(args.output) or ".", "_failed_entries.json")
        ensure_parent_dir(failed_path)
        with open(failed_path, "w", encoding="utf-8") as file_obj:
            json.dump(all_failed, file_obj, ensure_ascii=False, indent=2)

    summary = {
        "total": len(entries),
        "reviewed": len(all_results),
        "failed": len(all_failed),
        "output": args.output,
    }
    if all_failed:
        summary["failed_output"] = "_failed_entries.json"
    print(json.dumps(summary, ensure_ascii=False))


def run_suggest_fixes(args):
    config = load_config(args.config, "consistency_api")
    with open(args.review_results, "r", encoding="utf-8") as file_obj:
        review_results = json.load(file_obj)
    with open(args.issues, "r", encoding="utf-8") as file_obj:
        issues = json.load(file_obj)
    with open(args.background, "r", encoding="utf-8") as file_obj:
        novel_background = file_obj.read()

    fix_payload = suggest_consistency_fixes(config, review_results, issues, novel_background)
    if isinstance(fix_payload, dict) and "fixes" in fix_payload:
        fixes = fix_payload.get("fixes") or {}
        manual_review_items = fix_payload.get("manual_review_items") or []
        decisions = fix_payload.get("decisions") or []
    else:
        fixes = fix_payload
        manual_review_items = []
        decisions = []
    ensure_parent_dir(args.output)
    with open(args.output, "w", encoding="utf-8") as file_obj:
        json.dump(fixes, file_obj, ensure_ascii=False, indent=2)
    ensure_parent_dir(args.decisions_output)
    with open(args.decisions_output, "w", encoding="utf-8") as file_obj:
        json.dump(decisions, file_obj, ensure_ascii=False, indent=2)

    print(
        json.dumps(
            {
                "issues": len(issues),
                "suggested_fixes": len(fixes),
                "manual_review_count": len(manual_review_items),
                "decisions": len(decisions),
                "output": args.output,
                "decisions_output": args.decisions_output,
            },
            ensure_ascii=False,
        )
    )


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "suggest-fixes":
        run_suggest_fixes(parse_suggest_args(argv[1:]))
    else:
        review_args = parse_review_args(argv)
        with glossary_lock.single_instance(review_args.lock_file):
            run_review(review_args)


if __name__ == "__main__":
    main()
