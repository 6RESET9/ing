# -*- coding: utf-8 -*-
"""Debug trace writers for review and consistency API calls."""

import json
import threading
import time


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
                f"Short context: {short_entry.get('context_excerpt') or short_entry.get('context', '')}",
                f"Long context: {long_entry.get('context_excerpt') or long_entry.get('context', '')}",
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
                f"Context: {item.get('context_excerpt') or item.get('context', '')}",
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
