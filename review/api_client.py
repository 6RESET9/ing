# -*- coding: utf-8 -*-
"""LLM API request, response parsing, retry, and JSON extraction helpers."""

import json
import random
import re
import sys
import threading
import time

OPENAI_API_FORMAT = "openai"
GEMINI_API_FORMAT = "gemini"
DEFAULT_API_FORMAT = OPENAI_API_FORMAT
API_CALL_MAX_ATTEMPTS = 3
DEFAULT_API_TIMEOUT = 600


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


def resolve_api_timeout(config, fallback=DEFAULT_API_TIMEOUT):
    for key in ("api_timeout", "API_TIMEOUT"):
        if key not in config:
            continue
        try:
            timeout = int(config.get(key))
        except (TypeError, ValueError):
            continue
        if timeout > 0:
            return timeout
    return fallback


def call_api(config, messages, timeout=DEFAULT_API_TIMEOUT):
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
    timeout = resolve_api_timeout(config)
    for attempt in range(max_attempts):
        rate_limiter.wait_if_needed()
        try:
            return call_api(config, messages, timeout=timeout)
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
