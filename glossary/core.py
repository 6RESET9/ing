# -*- coding: utf-8 -*-
"""共享的术语审查纯逻辑。"""

from __future__ import annotations

from typing import Any

ALLOWED_EMOJIS = {"✅", "⚠️", "❌", "🗑️"}

GENDER_MALE = "男性"
GENDER_FEMALE = "女性"
GENDER_UNKNOWN = "未知性别"
INFO_PERSON = "人物"
INFO_ROLE = "角色"

ALLOWED_PERSON_INFOS = {f"{GENDER_MALE}{INFO_PERSON}", f"{GENDER_FEMALE}{INFO_PERSON}", f"{GENDER_UNKNOWN}{INFO_PERSON}"}
ALLOWED_ROLE_INFOS = {f"{GENDER_MALE}{INFO_ROLE}", f"{GENDER_FEMALE}{INFO_ROLE}", f"{GENDER_UNKNOWN}{INFO_ROLE}"}
ALLOWED_GENDERED_INFOS = ALLOWED_PERSON_INFOS | ALLOWED_ROLE_INFOS
CONTEXT_EXCERPT_LIMIT = 180
def detect_person_role_kind(info_text: str) -> str:
    text = normalize_text(info_text)
    if INFO_ROLE in text:
        return INFO_ROLE
    if INFO_PERSON in text:
        return INFO_PERSON
    return ""
def detect_gender_label(text: str) -> str:
    content = normalize_text(text)
    if not content:
        return ""

    if any(token in content for token in ("未知", "不明", "无法判断", "不确定")):
        return GENDER_UNKNOWN

    has_male = (GENDER_MALE in content) or ("男" in content)
    has_female = (GENDER_FEMALE in content) or ("女" in content)
    if has_male and has_female:
        return GENDER_UNKNOWN
    if has_male:
        return GENDER_MALE
    if has_female:
        return GENDER_FEMALE
    return ""
def normalize_gendered_info(source_info: str, suggested_info: str) -> str:
    """将 recommended_info 归一化为固定枚举值。

    仅当 source_info 本身是“人物/角色”类时才返回非空值。
    """
    kind = detect_person_role_kind(source_info)
    if not kind:
        return ""

    gender = detect_gender_label(suggested_info)
    if not gender:
        # 模型只写了“人物/角色”等不带性别的词时，归一化为未知性别。
        suggested = normalize_text(suggested_info)
        if suggested in {INFO_PERSON, INFO_ROLE}:
            gender = GENDER_UNKNOWN
        else:
            return ""

    normalized = f"{gender}{kind}"
    return normalized if normalized in ALLOWED_GENDERED_INFOS else ""
def normalize_text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def describe_translation_mismatch(short_translation: str, long_translation: str) -> str:
    short_text = normalize_text(short_translation)
    long_text = normalize_text(long_translation)
    if not short_text or not long_text or short_text in long_text:
        return ""

    details = []
    for char, label in (("·", "中点"), (" ", "空格"), ("-", "连字符"), ("/", "斜杠")):
        if char in short_text and char not in long_text:
            details.append(f"{label}“{char}”只在短译文中出现")
        elif char in long_text and char not in short_text:
            details.append(f"{label}“{char}”只在长译文中出现")
    if "/" in short_text:
        details.append("短译文包含斜杠多译法")
    if details:
        return f"差异点是{'、'.join(dict.fromkeys(details))}"
    return f"短译文“{short_text}”未完整出现在长译文“{long_text}”中"


def parse_bool(value: Any, field_name: str) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in {"true", "1", "yes"}:
            return True
        if lowered in {"false", "0", "no", ""}:
            return False
    if isinstance(value, (int, float)):
        return bool(value)
    raise ValueError(f"{field_name} 必须是布尔值")
def build_default_emoji(*, should_delete: bool, recommended_translation: str, original_translation: str) -> str:
    if should_delete:
        return "🗑️"
    if recommended_translation and recommended_translation != original_translation:
        return "⚠️"
    return "✅"
def normalize_review_item(model_item: dict[str, Any], source_entry: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(model_item, dict):
        raise ValueError("模型输出项必须是对象")

    original_translation = normalize_text(source_entry["chinese_translation"])
    recommended_translation = normalize_text(model_item.get("recommended_translation", ""))
    recommended_info = normalize_text(
        model_item.get("recommended_info")
        or model_item.get("recommended_category")
        or ""
    )
    should_delete = parse_bool(model_item.get("should_delete", False), "should_delete")
    deletion_reason = normalize_text(model_item.get("deletion_reason"))
    justification = normalize_text(model_item.get("justification")) or "模型未提供说明"
    emoji = normalize_text(model_item.get("judgment_emoji"))
    if emoji not in ALLOWED_EMOJIS:
        emoji = build_default_emoji(
            should_delete=should_delete,
            recommended_translation=recommended_translation,
            original_translation=original_translation,
        )

    normalized_info = ""
    kind = detect_person_role_kind(normalize_text(source_entry.get("category", "")))
    if kind and not should_delete:
        normalized_info = normalize_gendered_info(source_entry.get("category", ""), recommended_info)
        if not normalized_info:
            raise ValueError(f"人物/角色条目必须给出 recommended_info: {source_entry.get('korean_term', '')}")

    return {
        "korean_term": normalize_text(source_entry["korean_term"]),
        "original_translation": original_translation,
        "recommended_translation": "" if should_delete else recommended_translation,
        "category": normalize_text(source_entry["category"]),
        "context_excerpt": normalize_text(source_entry.get("context"))[:CONTEXT_EXCERPT_LIMIT],
        "recommended_info": normalized_info,
        "is_character": parse_bool(source_entry["is_character"], "is_character"),
        "should_delete": should_delete,
        "deletion_reason": deletion_reason if should_delete else "",
        "judgment_emoji": emoji,
        "justification": justification,
    }
def flatten_completed_batches(
    completed_batches: list[tuple[int, list[dict[str, Any]]]],
    total_entries: int,
) -> list[dict[str, Any]]:
    ordered: list[dict[str, Any] | None] = [None] * total_entries
    for start_index, batch_results in completed_batches:
        for offset, item in enumerate(batch_results):
            target_index = start_index + offset
            if target_index >= total_entries:
                raise ValueError("批次结果超出原始条目范围")
            ordered[target_index] = item

    missing = [index for index, item in enumerate(ordered) if item is None]
    if missing:
        raise ValueError(f"存在未填充的批次结果: {missing}")
    return [item for item in ordered if item is not None]
def get_effective_translation(entry: dict[str, Any]) -> str:
    return normalize_text(
        entry.get("recommended_translation") or entry.get("original_translation") or ""
    )
CHARACTER_PARTICLE_SUFFIXES = ("이랑", "이가", "한테", "에게", "랑", "이", "가", "은", "는", "을", "를")
MIN_SHORT_NAME_LENGTH, FULL_NAME_LENGTH = 2, 3
def strip_character_particle(term: str) -> str:
    for suffix in CHARACTER_PARTICLE_SUFFIXES:
        if term.endswith(suffix):
            stem = term[: -len(suffix)]
            if len(stem) >= MIN_SHORT_NAME_LENGTH:
                return stem
    return ""
def get_character_core(term: str, *, stop_at_full_name: bool = False) -> str:
    current = term
    while True:
        if stop_at_full_name and len(current) <= FULL_NAME_LENGTH:
            return current
        stripped = strip_character_particle(current)
        if not stripped:
            return current
        current = stripped
def is_particle_alias(short: dict[str, Any], full: dict[str, Any]) -> bool:
    if not (short["is_character"] and full["is_character"]):
        return False
    short_term = short["korean_term"]
    short_core = get_character_core(short_term)
    long_core = get_character_core(full["korean_term"], stop_at_full_name=True)
    if len(short_core) != MIN_SHORT_NAME_LENGTH or len(long_core) != FULL_NAME_LENGTH:
        return False
    if short_core != long_core[1:]:
        return False
    if short_term == short_core and len(short_term) >= FULL_NAME_LENGTH:
        return False
    return len(short["translation"]) < len(full["translation"])
def order_consistency_pair(first: dict[str, Any], second: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]] | None:
    first_term = first["korean_term"]
    second_term = second["korean_term"]
    if not first_term or first_term == second_term:
        return None
    if first_term in second_term:
        return first, second
    if second_term in first_term:
        return second, first
    if is_particle_alias(first, second):
        return first, second
    if is_particle_alias(second, first):
        return second, first
    return None
def find_consistency_issues(data: list[dict[str, Any]]) -> list[dict[str, Any]]:
    active = []
    for item in data:
        if parse_bool(item.get("should_delete", False), "should_delete"):
            continue
        effective_translation = get_effective_translation(item)
        if not effective_translation:
            continue
        active.append(
            {
                "korean_term": normalize_text(item.get("korean_term")),
                "translation": effective_translation,
                "is_character": parse_bool(item.get("is_character", False), "is_character"),
            }
        )

    active.sort(key=lambda entry: len(entry["korean_term"]))

    issues = []
    seen = set()
    for index, short in enumerate(active):
        for long_item in active[index + 1 :]:
            pair = order_consistency_pair(short, long_item)
            if not pair:
                continue
            short_item, long_match = pair
            short_term = short_item["korean_term"]
            short_translation = short_item["translation"]
            long_term = long_match["korean_term"]
            long_translation = long_match["translation"]
            key = (short_term, long_term)
            if short_translation not in long_translation and key not in seen:
                seen.add(key)
                issues.append(
                    {
                        "short_term": short_term,
                        "short_translation": short_translation,
                        "short_is_character": short_item["is_character"],
                        "long_term": long_term,
                        "long_translation": long_translation,
                        "long_is_character": long_match["is_character"],
                        "problem": f"'{short_translation}' 不是 '{long_translation}' 的子串",
                    }
                )
    return issues
def merge_result_lists(
    base_results: list[dict[str, Any]],
    updates: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    merged = []
    update_map = {}
    update_order = []
    for item in updates:
        term = normalize_text(item.get("korean_term"))
        if not term:
            continue
        if term not in update_map:
            update_order.append(term)
        update_map[term] = item

    seen = set()
    for item in base_results:
        term = normalize_text(item.get("korean_term"))
        if not term:
            continue
        merged.append(update_map.pop(term, item))
        seen.add(term)

    for term in update_order:
        if term in seen:
            continue
        extra_item = update_map.get(term)
        if extra_item is not None:
            merged.append(extra_item)
            seen.add(term)

    return merged
def normalize_fix_suggestions(items: list[dict[str, Any]]) -> dict[str, list[str]]:
    fixes = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        term = normalize_text(item.get("korean_term"))
        translation = normalize_text(item.get("recommended_translation"))
        reason = normalize_text(item.get("reason")) or "LLM 建议统一译名"
        if term and translation:
            fixes[term] = [translation, reason]
    return fixes
