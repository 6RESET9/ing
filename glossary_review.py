# -*- coding: utf-8 -*-
"""术语批量 AI 审查与一致性修正建议。"""

import argparse
import json
import os
import random
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import glossary_lock
from glossary_core import (
    flatten_completed_batches,
    merge_result_lists,
    normalize_fix_suggestions,
    normalize_review_item,
)
from glossary_helper import parse_output_detail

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
  "korean_term": "要修改的韩语术语",
  "recommended_translation": "建议新译文",
  "reason": "一句话说明原因"
}
如果某条不一致其实合理，不要输出这条，也不要输出数组以外的文字。"""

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

OPENAI_API_FORMAT = "openai"
GEMINI_API_FORMAT = "gemini"
DEFAULT_API_FORMAT = OPENAI_API_FORMAT
DEFAULT_REVIEW_TRACE_TEXT = "_review_debug_trace.txt"
DEFAULT_CONSISTENCY_TRACE_TEXT = "_consistency_debug_trace.txt"
API_CALL_MAX_ATTEMPTS = 3
REVIEW_BATCH_MAX_ATTEMPTS = 3


class GlobalRateLimiter:
    def __init__(self):
        self._pause_until = 0.0
        self._lock = threading.Lock()

    def pause_for(self, seconds):
        deadline = time.monotonic() + max(seconds, 0)
        with self._lock:
            self._pause_until = max(self._pause_until, deadline)

    def wait_if_needed(self):
        while True:
            with self._lock:
                remaining = self._pause_until - time.monotonic()
            if remaining <= 0:
                return
            time.sleep(min(remaining, 0.5))


rate_limiter = GlobalRateLimiter()


def log(message, level="INFO"):
    print(f"[{level}] {message}", file=sys.stderr, flush=True)


class JsonlTraceWriter:
    """将调试事件以 JSONL 追加写入文件。"""

    def __init__(self, path):
        self.path = str(path or "").strip()
        self._lock = threading.Lock()

    def write(self, payload):
        if not self.path:
            return
        data = {"time": time.strftime("%Y-%m-%d %H:%M:%S"), **dict(payload or {})}
        line = json.dumps(data, ensure_ascii=False)
        with self._lock:
            with open(self.path, "a", encoding="utf-8") as file_obj:
                file_obj.write(f"{line}\n")


def _stringify_block(value):
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    return json.dumps(value, ensure_ascii=False, indent=2)


def _build_issue_lines(issue_payload):
    if not isinstance(issue_payload, list):
        return []

    lines = ["Issues:"]
    for index, issue in enumerate(issue_payload, start=1):
        short_entry = issue.get("short_entry") or {}
        long_entry = issue.get("long_entry") or {}
        lines.extend(
            [
                f"Issue {index}:",
                f"Short term: {issue.get('short_term', '')}",
                f"Long term: {issue.get('long_term', '')}",
                f"Short translation: {short_entry.get('recommended_translation') or short_entry.get('original_translation') or ''}",
                f"Long translation: {long_entry.get('recommended_translation') or long_entry.get('original_translation') or ''}",
                f"Short context: {short_entry.get('context', '')}",
                f"Long context: {long_entry.get('context', '')}",
            ]
        )
    return lines


def _build_review_lines(normalized_results):
    if not isinstance(normalized_results, list):
        return []

    lines = ["Entries:"]
    for index, item in enumerate(normalized_results, start=1):
        lines.extend(
            [
                f"Entry {index}:",
                f"Korean term: {item.get('korean_term', '')}",
                f"Original translation: {item.get('original_translation', '')}",
                f"Recommended translation: {item.get('recommended_translation', '')}",
                f"Category: {item.get('category', '')}",
                f"Context: {item.get('context', '')}",
                f"Model opinion: {item.get('justification', '')}",
            ]
        )
    return lines


def format_debug_trace_entry(payload):
    data = {"time": time.strftime("%Y-%m-%d %H:%M:%S"), **dict(payload or {})}
    lines = [
        "=" * 80,
        f"Time: {data['time']}",
        f"Stage: {data.get('stage', '')}",
        f"Event: {data.get('event', '')}",
    ]

    if data.get("batch_index") is not None and data.get("total_batches") is not None:
        lines.append(
            f"Batch: {int(data['batch_index']) + 1}/{int(data['total_batches'])}"
        )
    if data.get("offset") is not None:
        lines.append(f"Offset: {data['offset']}")
    if data.get("attempt") is not None:
        lines.append(f"Attempt: {data['attempt']}")

    messages = data.get("messages") or []
    system_parts = []
    user_parts = []
    for message in messages:
        role = str(message.get("role") or "").strip()
        content = str(message.get("content") or "").strip()
        if not content:
            continue
        if role == "system":
            system_parts.append(content)
        elif role == "user":
            user_parts.append(content)

    if system_parts:
        lines.extend(["", "System prompt:", "\n\n".join(system_parts)])
    if user_parts:
        lines.extend(["", "User prompt:", "\n\n".join(user_parts)])

    issue_lines = _build_issue_lines(data.get("issue_payload"))
    if issue_lines:
        lines.extend(["", *issue_lines])

    review_lines = _build_review_lines(data.get("normalized_results"))
    if review_lines:
        lines.extend(["", *review_lines])

    normalized_suggestions = data.get("normalized_suggestions")
    if normalized_suggestions:
        lines.extend(["", "Model opinion:", _stringify_block(normalized_suggestions)])

    error_text = str(data.get("error") or "").strip()
    if error_text:
        lines.extend(["", "Error:", error_text])

    thoughts = str(data.get("thoughts") or "").strip()
    if thoughts:
        lines.extend(["", "Thoughts:", thoughts])

    raw_response = _stringify_block(data.get("raw_response"))
    if raw_response:
        lines.extend(["", "Raw response:", raw_response])

    parsed_response = data.get("parsed_response")
    if parsed_response is not None:
        lines.extend(["", "Parsed response:", _stringify_block(parsed_response)])

    return "\n".join(lines).rstrip() + "\n\n"


class TextTraceWriter:
    """将调试事件以可读文本追加写入文件。"""

    def __init__(self, path):
        self.path = str(path or "").strip()
        self._lock = threading.Lock()

    def write(self, payload):
        if not self.path:
            return
        with self._lock:
            with open(self.path, "a", encoding="utf-8") as file_obj:
                file_obj.write(format_debug_trace_entry(payload))


class CompositeTraceWriter:
    """同时写入多个调试输出。"""

    def __init__(self, writers):
        self._writers = [writer for writer in writers if writer]

    def write(self, payload):
        for writer in self._writers:
            writer.write(payload)


def build_trace_writer(path):
    trace_path = str(path or "").strip()
    if not trace_path:
        return None
    if trace_path.lower().endswith(".txt"):
        return TextTraceWriter(trace_path)
    return JsonlTraceWriter(trace_path)


def build_trace_writers(*paths):
    seen = set()
    writers = []
    for path in paths:
        trace_path = str(path or "").strip()
        if not trace_path or trace_path in seen:
            continue
        seen.add(trace_path)
        writer = build_trace_writer(trace_path)
        if writer:
            writers.append(writer)
    if not writers:
        return None
    if len(writers) == 1:
        return writers[0]
    return CompositeTraceWriter(writers)


def normalize_api_format(value, base_url=""):
    text = str(value or "").strip().lower()
    if text in {OPENAI_API_FORMAT, GEMINI_API_FORMAT}:
        return text

    base_url_text = str(base_url or "").strip().lower()
    if base_url_text.endswith("/v1beta") and "/openai" not in base_url_text:
        return GEMINI_API_FORMAT
    return DEFAULT_API_FORMAT


def split_inline_thoughts(content):
    text = str(content or "").strip()
    if not text:
        return "", ""

    match = re.match(
        r"^\s*(?:\*\*)?(?:thinking|thoughts)(?:\*\*)?\s*:?\s*"
        r"(?P<thoughts>.*?)"
        r"(?=\n\s*(?:\*\*)?(?:translation|answer|output|final answer)(?:\*\*)?\s*:|\n\s*```(?:json)?|\n\s*[\[{])",
        text,
        re.IGNORECASE | re.DOTALL,
    )
    if not match:
        return "", text

    thoughts = match.group("thoughts").strip()
    remaining = text[match.end() :].lstrip()
    remaining = re.sub(
        r"^\s*(?:\*\*)?(?:translation|answer|output|final answer)(?:\*\*)?\s*:?\s*",
        "",
        remaining,
        flags=re.IGNORECASE,
    ).lstrip()
    return thoughts, remaining or text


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

    for shared_key in ("MAX_WORKERS", "BATCH_SIZE", "default_directory"):
        if shared_key in raw_config and shared_key not in config:
            config[shared_key] = raw_config[shared_key]
    for shared_key in ("max_workers", "batch_size"):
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


def build_gemini_contents(messages):
    contents = []
    for message in messages:
        role = str(message.get("role") or "").strip().lower()
        content = str(message.get("content") or "").strip()
        if not content or role == "system":
            continue
        contents.append(
            {
                "role": "model" if role == "assistant" else "user",
                "parts": [{"text": content}],
            }
        )
    return contents


def build_api_request(config, messages):
    api_format = normalize_api_format(
        config.get("api_format", ""), config.get("base_url", "")
    )
    base_url = config["base_url"].rstrip("/")
    if api_format == GEMINI_API_FORMAT:
        payload = {
            "contents": build_gemini_contents(messages),
            "generationConfig": {
                "temperature": 0.1,
                "thinkingConfig": {"includeThoughts": True},
            },
        }
        system_prompt = "\n\n".join(
            str(message.get("content") or "").strip()
            for message in messages
            if str(message.get("role") or "").strip().lower() == "system"
            and str(message.get("content") or "").strip()
        )
        if system_prompt:
            payload["systemInstruction"] = {"parts": [{"text": system_prompt}]}
        return {
            "url": f"{base_url}/models/{config['model']}:generateContent",
            "data": json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            "headers": {
                "Authorization": f"Bearer {config['api_key']}",
                "x-goog-api-key": config["api_key"],
                "Content-Type": "application/json",
            },
        }

    payload = {
        "model": config["model"],
        "messages": messages,
        "temperature": 0.1,
    }
    return {
        "url": f"{base_url}/chat/completions",
        "data": json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        "headers": {
            "Authorization": f"Bearer {config['api_key']}",
            "Content-Type": "application/json",
        },
    }


def extract_response_bundle(payload, api_format):
    normalized_format = normalize_api_format(api_format)
    if normalized_format == GEMINI_API_FORMAT:
        candidates = payload.get("candidates") or []
        if not candidates:
            raise RuntimeError("Gemini 响应缺少 candidates")
        parts = ((candidates[0] or {}).get("content") or {}).get("parts") or []
        thought_parts = []
        content_parts = []
        for part in parts:
            text = str(part.get("text") or "").strip()
            if not text:
                continue
            if part.get("thought"):
                thought_parts.append(text)
            else:
                content_parts.append(text)
        raw_content = "\n\n".join(content_parts).strip()
        content = raw_content
        if not content:
            raise RuntimeError("Gemini 响应缺少正文内容")
        inline_thoughts, content = split_inline_thoughts(content)
        return {
            "content": content,
            "thoughts": "\n\n".join(thought_parts).strip() or inline_thoughts,
            "raw_content": raw_content,
            "raw_payload": payload,
        }

    choices = payload.get("choices") or []
    if not choices:
        raise RuntimeError("OpenAI 响应缺少 choices")
    message = (choices[0] or {}).get("message") or {}
    raw_content = str(message.get("content") or "").strip()
    if not raw_content:
        raise RuntimeError("OpenAI 响应缺少 message.content")
    content = raw_content
    inline_thoughts, content = split_inline_thoughts(content)
    return {
        "content": content,
        "thoughts": inline_thoughts,
        "raw_content": raw_content,
        "raw_payload": payload,
    }


def call_api(config, messages, timeout=120):
    import ssl
    import urllib.error
    import urllib.request

    request_payload = build_api_request(config, messages)
    request = urllib.request.Request(
        url=request_payload["url"],
        data=request_payload["data"],
        headers=request_payload["headers"],
        method="POST",
    )

    try:
        with urllib.request.urlopen(
            request, timeout=timeout, context=ssl.create_default_context()
        ) as response:
            payload = json.loads(response.read().decode("utf-8"))
        return extract_response_bundle(payload, config.get("api_format", ""))
    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8", errors="replace")[:200]
        raise RuntimeError(f"HTTP {error.code}: {body}") from error


def call_api_with_retry(config, messages, max_attempts=API_CALL_MAX_ATTEMPTS):
    for attempt in range(max_attempts):
        rate_limiter.wait_if_needed()
        try:
            return call_api(config, messages)
        except Exception as error:
            error_text = str(error)
            is_rate_limit = "429" in error_text or "too many" in error_text.lower()
            if is_rate_limit:
                wait_seconds = (10 * (2**attempt)) + random.uniform(0, 2)
                log(f"命中 429，暂停 {wait_seconds:.1f}s 后重试", "WARN")
                rate_limiter.pause_for(wait_seconds)
                rate_limiter.wait_if_needed()
            elif attempt < max_attempts - 1:
                wait_seconds = (2**attempt) + random.uniform(0, 1)
                log(f"API 调用失败，{wait_seconds:.1f}s 后重试: {error_text[:120]}", "WARN")
                time.sleep(wait_seconds)
            else:
                raise
    raise RuntimeError("API 调用重试后仍失败")


def parse_json_response(text):
    if not text:
        return None
    stripped = text.strip()
    fenced = re.search(r"```(?:json)?\s*(.*?)```", stripped, re.DOTALL)
    if fenced:
        stripped = fenced.group(1).strip()

    try:
        return json.loads(stripped)
    except json.JSONDecodeError:
        pass

    match = re.search(r"(\[.*\])", stripped, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(1))
        except json.JSONDecodeError:
            return None
    return None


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
        payload.append(
            {
                **issue,
                "short_entry": review_map.get(issue["short_term"], {}),
                "long_entry": review_map.get(issue["long_term"], {}),
            }
        )
    return payload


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


def suggest_consistency_fixes(config, review_results, issues, novel_background, batch_size=20, progress_callback=None):
    if not issues:
        return {}

    trace_writer = None
    if config.get("debug_trace") or config.get("debug_text_trace"):
        trace_writer = build_trace_writers(
            config.get("debug_trace"), config.get("debug_text_trace")
        )

    suggestions = {}
    for offset in range(0, len(issues), batch_size):
        issue_batch = issues[offset : offset + batch_size]
        payload = build_issue_payload(issue_batch, review_results)
        messages = [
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
                    f"待判断的一致性问题:\n{json.dumps(payload, ensure_ascii=False, indent=2)}"
                ),
            },
        ]
        response_bundle = call_api_with_retry(config, messages)
        raw_items = parse_json_response(response_bundle["content"])
        try:
            suggestion_items = extract_fix_suggestion_items(raw_items)
        except ValueError:
            compact = " ".join(str(response_bundle["content"] or "").split())[:180]
            log(f"LLM 修正建议格式异常，跳过该批次: {compact}", "WARN")
            if trace_writer:
                trace_writer.write(
                    {
                        "stage": "consistency",
                        "event": "batch_error",
                        "offset": offset,
                        "batch_size": batch_size,
                        "issue_payload": payload,
                        "messages": messages,
                        "raw_response": response_bundle.get("raw_content", response_bundle["content"]),
                        "thoughts": response_bundle.get("thoughts", ""),
                        "parsed_response": raw_items,
                        "error": "修正建议返回格式异常",
                    }
                )
            if progress_callback:
                progress_callback(min(offset + batch_size, len(issues)), len(issues))
            continue
        suggestions.update(normalize_fix_suggestions(suggestion_items))
        if trace_writer:
            trace_writer.write(
                {
                    "stage": "consistency",
                    "event": "batch_success",
                    "offset": offset,
                    "batch_size": batch_size,
                    "issue_payload": payload,
                    "messages": messages,
                        "raw_response": response_bundle.get("raw_content", response_bundle["content"]),
                        "thoughts": response_bundle.get("thoughts", ""),
                    "parsed_response": raw_items,
                    "normalized_suggestions": normalize_fix_suggestions(suggestion_items),
                }
            )
        if progress_callback:
            progress_callback(min(offset + batch_size, len(issues)), len(issues))

    return suggestions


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
    return parser.parse_args(argv)


def resolve_retry_base_results_path(args):
    if not args.retry_failed:
        return None
    if args.base_results:
        return args.base_results
    if os.path.exists(args.output):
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
    base_results_path = resolve_retry_base_results_path(args)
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
                with open(args.output, "w", encoding="utf-8") as file_obj:
                    json.dump(all_results, file_obj, ensure_ascii=False, indent=2)

                pending_entries = []
                for batch_index in sorted(pending_batch_indices):
                    pending_entries.extend(indexed_batches[batch_index][1])
                pending_path = os.path.join(os.path.dirname(args.output) or ".", "_pending_entries.json")
                with open(pending_path, "w", encoding="utf-8") as file_obj:
                    json.dump(pending_entries, file_obj, ensure_ascii=False, indent=2)

                if all_failed:
                    failed_path = os.path.join(
                        os.path.dirname(args.output) or ".",
                        "_failed_entries.json",
                    )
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

    with open(args.output, "w", encoding="utf-8") as file_obj:
        json.dump(all_results, file_obj, ensure_ascii=False, indent=2)

    pending_path = os.path.join(os.path.dirname(args.output) or ".", "_pending_entries.json")
    if os.path.exists(pending_path):
        os.remove(pending_path)

    if all_failed:
        failed_path = os.path.join(os.path.dirname(args.output) or ".", "_failed_entries.json")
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

    fixes = suggest_consistency_fixes(config, review_results, issues, novel_background)
    with open(args.output, "w", encoding="utf-8") as file_obj:
        json.dump(fixes, file_obj, ensure_ascii=False, indent=2)

    print(
        json.dumps(
            {
                "issues": len(issues),
                "suggested_fixes": len(fixes),
                "output": args.output,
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
