# -*- coding: utf-8 -*-
"""术语数据处理工具。"""

import argparse
import io
import json
import os
import re
import sys

from glossary.core import find_consistency_issues, merge_result_lists, normalize_text


ARTIFACT_DIR = ".run_artifacts"


def artifact_path(filename):
    return os.path.join(ARTIFACT_DIR, filename)


def _ensure_parent_dir(path):
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)


class _NullTextStream:
    """无控制台场景下的兜底输出流，避免 stdout/stderr 为 None 导致崩溃。"""

    encoding = "utf-8"

    def write(self, _text):
        return 0

    def flush(self):
        return None

    def isatty(self):
        return False


def _wrap_utf8_stream(stream):
    """在可用时将控制台流包装为 UTF-8；不可用时返回静默流。"""
    if stream is None:
        return _NullTextStream()
    buffer = getattr(stream, "buffer", None)
    if buffer is None:
        return stream
    return io.TextIOWrapper(buffer, encoding="utf-8", errors="replace")


if sys.platform == "win32":
    sys.stdout = _wrap_utf8_stream(sys.stdout)
    sys.stderr = _wrap_utf8_stream(sys.stderr)


def parse_output_detail(filepath, limit=None, offset=0):
    """解析 output_detail.txt，返回结构化术语列表。"""
    with open(filepath, "r", encoding="utf-8") as file_obj:
        content = file_obj.read().replace("\r\n", "\n").replace("\r", "\n")

    blocks = content.split("原文：")[1:]
    character_keywords = [
        "角色",
        "神秘/传说人物",
        "人物",
        "男性人物",
        "女性人物",
        "未知性别人",
        "家族",
    ]
    entries = []
    parsed_count = 0

    pattern = re.compile(
        r"^(?P<korean_term>.*?)\n"
        r"译文：(?P<translation>.*?)\n"
        r"备注：(?P<category>.*?)\n"
        r"出现次数：(?P<count>.*?)\n"
        r"参考文本：.*?\n"
        r"(?P<context>.*)",
        re.DOTALL,
    )

    for block in blocks:
        match = pattern.search(block)
        if not match:
            continue

        parsed_count += 1
        if parsed_count <= offset:
            continue

        data = match.groupdict()
        category = normalize_text(data["category"])
        korean_term = normalize_text(data["korean_term"])
        context = normalize_text(data["context"]).replace("“", "")[:2000]
        entries.append(
            {
                "korean_term": korean_term,
                "chinese_translation": normalize_text(data["translation"]),
                "category": category,
                "count": normalize_text(data["count"]),
                "is_character": any(keyword in category for keyword in character_keywords),
                "context": context or f"未找到术语 '{korean_term}' 的上下文。",
            }
        )

        if limit and len(entries) >= limit:
            break

    return entries


def count_entries(filepath):
    with open(filepath, "r", encoding="utf-8") as file_obj:
        return file_obj.read().count("原文：")


def merge_results(input_paths, output_path):
    merged = []
    for path in input_paths:
        with open(path, "r", encoding="utf-8") as file_obj:
            data = json.load(file_obj)
        if isinstance(data, list):
            merged = merge_result_lists(merged, data)

    _ensure_parent_dir(output_path)
    with open(output_path, "w", encoding="utf-8") as file_obj:
        json.dump(merged, file_obj, ensure_ascii=False, indent=2)

    print(json.dumps({"total": len(merged), "output": output_path}, ensure_ascii=False))


def build_log_entry(item):
    korean = normalize_text(item.get("korean_term"))
    original_trans = normalize_text(item.get("original_translation"))
    recommended = normalize_text(item.get("recommended_translation"))
    category_info = normalize_text(item.get("category"))
    recommended_info = normalize_text(item.get("recommended_info"))
    should_delete = bool(item.get("should_delete", False))
    justification = normalize_text(item.get("justification"))
    deletion_reason = normalize_text(item.get("deletion_reason"))
    emoji = normalize_text(item.get("judgment_emoji"))

    if should_delete:
        return {
            "术语原文": korean,
            "原译文": original_trans,
            "info": category_info,
            "操作": "删除",
            "新译文": "",
            "判断结果": emoji,
            "判断依据": f"{deletion_reason}: {justification}".strip(": "),
        }

    info_changed = bool(recommended_info and recommended_info != category_info)
    translation_changed = bool(recommended and recommended != original_trans)
    action = "修改" if translation_changed or info_changed else "保留"

    final_info = recommended_info or category_info
    if info_changed:
        justification = f"{justification} [info修正: {category_info} -> {recommended_info}]".strip()
    return {
        "术语原文": korean,
        "原译文": original_trans,
        "info": final_info,
        "操作": action,
        "新译文": recommended or original_trans,
        "判断结果": emoji,
        "判断依据": justification,
    }


def write_results(results_path, output_path, log_path, original_path, merge=False):
    import pandas as pd

    with open(results_path, "r", encoding="utf-8") as file_obj:
        results = json.load(file_obj)

    original_df = pd.read_excel(original_path, engine="openpyxl")
    existing_output_df = None
    existing_log_df = None
    if merge and os.path.exists(output_path):
        existing_output_df = pd.read_excel(output_path, engine="openpyxl")
    if merge and os.path.exists(log_path):
        existing_log_df = pd.read_excel(log_path, engine="openpyxl")

    original_cols = original_df.columns.tolist()
    src_col = original_cols[0]
    dst_col = original_cols[1]
    info_col = None
    for col in original_cols[2:]:
        if normalize_text(col).lower() == "info":
            info_col = col
            break

    result_map = {}
    for item in results:
        term = normalize_text(item.get("korean_term"))
        if term:
            result_map[term] = item

    existing_output_map = {}
    if existing_output_df is not None:
        output_cols = existing_output_df.columns.tolist()
        for _, row in existing_output_df.iterrows():
            existing_output_map[normalize_text(row[output_cols[0]])] = row.to_dict()

    kept_rows = []
    log_entries = []
    seen_terms = set()
    for _, row in original_df.iterrows():
        term = normalize_text(row[src_col])
        item = result_map.get(term)
        seen_terms.add(term)

        if item is None:
            kept_rows.append(existing_output_map.get(term, row.to_dict()))
            continue

        log_entries.append(build_log_entry(item))
        if item.get("should_delete", False):
            continue

        updated_row = row.to_dict()
        recommended = normalize_text(item.get("recommended_translation"))
        if recommended:
            updated_row[dst_col] = recommended
        recommended_info = normalize_text(item.get("recommended_info"))
        if info_col and recommended_info:
            updated_row[info_col] = recommended_info
        kept_rows.append(updated_row)

    for term, item in result_map.items():
        if term in seen_terms or item.get("should_delete", False):
            continue
        new_info = normalize_text(item.get("recommended_info")) or normalize_text(item.get("category"))
        kept_rows.append(
            {
                src_col: term,
                dst_col: normalize_text(item.get("recommended_translation"))
                or normalize_text(item.get("original_translation")),
                **{
                    column: (new_info if info_col and column == info_col else "")
                    for column in original_cols[2:]
                },
            }
        )
        log_entries.append(build_log_entry(item))

    final_df = pd.DataFrame(kept_rows, columns=original_cols)
    with pd.ExcelWriter(output_path, engine="xlsxwriter") as writer:
        final_df.to_excel(writer, index=False, sheet_name="Sheet1")
        writer.sheets["Sheet1"].autofilter(0, 0, max(final_df.shape[0], 1), final_df.shape[1] - 1)

    if existing_log_df is not None:
        log_df = pd.concat([existing_log_df, pd.DataFrame(log_entries)], ignore_index=True)
    else:
        log_df = pd.DataFrame(log_entries)

    with pd.ExcelWriter(log_path, engine="xlsxwriter") as writer:
        log_df.to_excel(writer, index=False, sheet_name="Modifications")
        writer.sheets["Modifications"].autofilter(0, 0, max(log_df.shape[0], 1), log_df.shape[1] - 1)

    summary = {
        "total": len(results),
        "deleted": sum(1 for entry in log_entries if entry["操作"] == "删除"),
        "modified": sum(1 for entry in log_entries if entry["操作"] == "修改"),
        "kept": sum(1 for entry in log_entries if entry["操作"] == "保留"),
        "merged": merge,
        "output": output_path,
        "log": log_path,
    }
    print(json.dumps(summary, ensure_ascii=False))


def extract_consistency(input_path, output_path):
    with open(input_path, "r", encoding="utf-8") as file_obj:
        results = json.load(file_obj)

    extracted = []
    for item in results:
        extracted.append(
            {
                "korean_term": normalize_text(item.get("korean_term")),
                "original_translation": normalize_text(item.get("original_translation")),
                "recommended_translation": normalize_text(item.get("recommended_translation")),
                "category": normalize_text(item.get("category")),
                "is_character": bool(item.get("is_character", False)),
                "should_delete": bool(item.get("should_delete", False)),
                "judgment_emoji": normalize_text(item.get("judgment_emoji")),
            }
        )

    _ensure_parent_dir(output_path)
    with open(output_path, "w", encoding="utf-8") as file_obj:
        json.dump(extracted, file_obj, ensure_ascii=False, indent=2)

    print(json.dumps({"total": len(extracted), "output": output_path}, ensure_ascii=False))


def check_consistency(input_path, output_path):
    with open(input_path, "r", encoding="utf-8") as file_obj:
        results = json.load(file_obj)

    issues = find_consistency_issues(results)
    _ensure_parent_dir(output_path)
    with open(output_path, "w", encoding="utf-8") as file_obj:
        json.dump(issues, file_obj, ensure_ascii=False, indent=2)

    print(
        json.dumps(
            {
                "active_terms": sum(
                    1 for item in results if not item.get("should_delete", False)
                ),
                "issues_found": len(issues),
                "output": output_path,
            },
            ensure_ascii=False,
        )
    )


def apply_fixes(input_path, fixes_path):
    with open(input_path, "r", encoding="utf-8") as file_obj:
        data = json.load(file_obj)
    with open(fixes_path, "r", encoding="utf-8") as file_obj:
        fixes = json.load(file_obj)

    fixed_count = 0
    for entry in data:
        term = normalize_text(entry.get("korean_term"))
        if term not in fixes:
            continue
        new_translation, reason = fixes[term]
        old_translation = normalize_text(
            entry.get("recommended_translation") or entry.get("original_translation")
        )
        entry["recommended_translation"] = normalize_text(new_translation)
        entry["judgment_emoji"] = "⚠️"
        justification = normalize_text(entry.get("justification"))
        entry["justification"] = (
            f"{justification} [一致性修正: {old_translation} -> {new_translation}; {reason}]"
        ).strip()
        fixed_count += 1
        print(f"  Fixed: {term}: {old_translation} -> {new_translation}")

    with open(input_path, "w", encoding="utf-8") as file_obj:
        json.dump(data, file_obj, ensure_ascii=False, indent=2)

    print(json.dumps({"total": len(data), "fixed": fixed_count}, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(description="术语数据处理工具")
    subparsers = parser.add_subparsers(dest="command")

    parse_parser = subparsers.add_parser("parse", help="解析 output_detail.txt")
    parse_parser.add_argument("--input", required=True)
    parse_parser.add_argument("--offset", type=int, default=0)
    parse_parser.add_argument("--limit", type=int)
    parse_parser.add_argument("--output")

    count_parser = subparsers.add_parser("count", help="计算术语总数")
    count_parser.add_argument("--input", required=True)

    write_parser = subparsers.add_parser("write", help="将审查结果写入 Excel")
    write_parser.add_argument("--input", required=True)
    write_parser.add_argument("--output", required=True)
    write_parser.add_argument("--log", required=True)
    write_parser.add_argument("--original", required=True)
    write_parser.add_argument("--merge", action="store_true")

    merge_parser = subparsers.add_parser("merge-results", help="合并多个结果文件")
    merge_parser.add_argument("--inputs", nargs="+", required=True)
    merge_parser.add_argument("--output", required=True)

    extract_parser = subparsers.add_parser("extract-consistency", help="导出一致性数据")
    extract_parser.add_argument("--input", required=True)
    extract_parser.add_argument("--output", default=artifact_path("_consistency_data.json"))

    check_parser = subparsers.add_parser("check-consistency", help="检查子串一致性")
    check_parser.add_argument("--input", required=True)
    check_parser.add_argument("--output", default=artifact_path("_consistency_issues.json"))

    fix_parser = subparsers.add_parser("apply-fixes", help="应用一致性修正")
    fix_parser.add_argument("--input", required=True)
    fix_parser.add_argument("--fixes", required=True)

    args = parser.parse_args()
    if args.command == "parse":
        entries = parse_output_detail(args.input, limit=args.limit, offset=args.offset)
        result = json.dumps(entries, ensure_ascii=False, indent=2)
        if args.output:
            _ensure_parent_dir(args.output)
            with open(args.output, "w", encoding="utf-8") as file_obj:
                file_obj.write(result)
            print(json.dumps({"count": len(entries), "output": args.output}, ensure_ascii=False))
        else:
            print(result)
    elif args.command == "count":
        print(json.dumps({"total": count_entries(args.input)}, ensure_ascii=False))
    elif args.command == "write":
        write_results(args.input, args.output, args.log, args.original, merge=args.merge)
    elif args.command == "merge-results":
        merge_results(args.inputs, args.output)
    elif args.command == "extract-consistency":
        extract_consistency(args.input, args.output)
    elif args.command == "check-consistency":
        check_consistency(args.input, args.output)
    elif args.command == "apply-fixes":
        apply_fixes(args.input, args.fixes)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
