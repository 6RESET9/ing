import argparse
import io
import json
import os
import sys
from argparse import Namespace
from contextlib import redirect_stdout

from glossary import helper as glossary_helper
from glossary import lock as glossary_lock
import glossary_review

ARTIFACT_DIR = ".run_artifacts"


def artifact_path(filename):
    return os.path.join(ARTIFACT_DIR, filename)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="术语校对自动编排脚本")
    parser.add_argument("--config", default="cfg.local.json")
    parser.add_argument("--detail", default="output_detail.txt")
    parser.add_argument("--background", default="简介.txt")
    parser.add_argument("--original", default="output.xlsx")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--review-output", default=artifact_path("review_results.json"))
    parser.add_argument("--retry-output", default=artifact_path("review_results_retry.json"))
    parser.add_argument("--issues-output", default=artifact_path("consistency_issues.json"))
    parser.add_argument(
        "--remaining-issues-output",
        default=artifact_path("remaining_consistency_issues.json"),
    )
    parser.add_argument(
        "--consistency-decisions-output",
        default=artifact_path("consistency_decisions.json"),
    )
    parser.add_argument("--fixes-output", default=artifact_path("auto_fixes.json"))
    parser.add_argument("--final-output", default="glossary_output.xlsx")
    parser.add_argument("--log-output", default="modified.xlsx")
    parser.add_argument("--consistency-only", action="store_true")
    parser.add_argument("--lock-file", default=".glossary_pipeline.lock")
    parser.add_argument("--apply-fixes", action="store_true")
    return parser.parse_args(argv)


def extract_summary(output_text):
    for line in reversed(output_text.splitlines()):
        line = line.strip()
        if not line:
            continue
        try:
            parsed = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict):
            return parsed
    return {}


def run_and_capture(func, args):
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        func(args)
    output_text = buffer.getvalue()
    if output_text:
        sys.stdout.write(output_text)
    return extract_summary(output_text)


def invoke_review(args, progress_callback=None, cancel_event=None):
    return run_and_capture(
        lambda a: glossary_review.run_review(a, progress_callback=progress_callback, cancel_event=cancel_event),
        args,
    )


def invoke_check_consistency(args):
    return run_and_capture(
        lambda value: glossary_helper.check_consistency(value.input, value.output),
        args,
    )


def invoke_apply_fixes(args):
    return run_and_capture(
        lambda value: glossary_helper.apply_fixes(value.input, value.fixes),
        args,
    )


def invoke_write_results(args):
    return run_and_capture(
        lambda value: glossary_helper.write_results(
            value.input,
            value.output,
            value.log,
            value.original,
        ),
        args,
    )


def build_review_args(config, detail, background, output, limit=None):
    return Namespace(
        config=config,
        detail=detail,
        retry_failed=None,
        background=background,
        output=output,
        base_results=None,
        offset=0,
        limit=limit,
    )


def build_retry_args(config, failed_input, base_results, background, output):
    return Namespace(
        config=config,
        detail=None,
        retry_failed=failed_input,
        background=background,
        output=output,
        base_results=base_results,
        offset=0,
        limit=None,
    )


def build_issue_args(input_path, output_path):
    return Namespace(input=input_path, output=output_path)


def build_apply_args(input_path, fixes_path):
    return Namespace(input=input_path, fixes=fixes_path)


def build_write_args(input_path, output_path, log_path, original_path):
    return Namespace(
        input=input_path,
        output=output_path,
        log=log_path,
        original=original_path,
    )


def resolve_failed_output(review_output, failed_output):
    failed_output = failed_output or "_failed_entries.json"
    if os.path.isabs(failed_output) or os.path.dirname(failed_output):
        return failed_output
    review_dir = os.path.dirname(review_output)
    if not review_dir:
        return failed_output
    return os.path.join(review_dir, failed_output)


def maybe_retry_failed(args, first_summary, progress_callback=None, cancel_event=None):
    failed_count = int(first_summary.get("failed", 0) or 0)
    if failed_count <= 0:
        return first_summary

    retry_args = build_retry_args(
        args.config,
        resolve_failed_output(args.review_output, first_summary.get("failed_output")),
        args.review_output,
        args.background,
        args.retry_output,
    )
    retry_summary = invoke_review(retry_args, progress_callback=progress_callback, cancel_event=cancel_event)
    if int(retry_summary.get("failed", 0) or 0) > 0:
        raise RuntimeError("失败条目重跑后仍未清空，请检查 _failed_entries.json")
    return retry_summary


def resolve_review_results(args, phase_callback=None, progress_callback=None, cancel_event=None):
    if args.consistency_only:
        if not os.path.exists(args.review_output):
            raise FileNotFoundError(
                f"未找到审查结果文件: {args.review_output}，请先运行 glossary_review.py"
            )
        return args.review_output

    if phase_callback:
        phase_callback(1, "批量AI审查")
    first_summary = invoke_review(
        build_review_args(
            args.config,
            args.detail,
            args.background,
            args.review_output,
            limit=args.limit,
        ),
        progress_callback=progress_callback,
        cancel_event=cancel_event,
    )
    if cancel_event and cancel_event.is_set():
        return args.review_output
    if phase_callback and int(first_summary.get("failed", 0) or 0) > 0:
        phase_callback(1, "重跑失败条目")
    review_summary = maybe_retry_failed(args, first_summary, progress_callback=progress_callback, cancel_event=cancel_event)
    return review_summary.get("output", args.review_output)


def run_pipeline(args, phase_callback=None, progress_callback=None, cancel_event=None):
    review_results = resolve_review_results(
        args,
        phase_callback=phase_callback,
        progress_callback=progress_callback,
        cancel_event=cancel_event,
    )
    if cancel_event and cancel_event.is_set():
        return {}

    if phase_callback:
        phase_callback(2, "一致性检测")
    invoke_check_consistency(build_issue_args(review_results, args.issues_output))
    if cancel_event and cancel_event.is_set():
        return {}

    if args.apply_fixes:
        if phase_callback:
            phase_callback(3, "应用修正")
        invoke_apply_fixes(build_apply_args(review_results, args.fixes_output))
        if cancel_event and cancel_event.is_set():
            return {}
        if phase_callback:
            phase_callback(4, "一致性复查")
        invoke_check_consistency(build_issue_args(review_results, args.remaining_issues_output))
        if cancel_event and cancel_event.is_set():
            return {}
        if phase_callback:
            phase_callback(4, "输出Excel")
        invoke_write_results(
            build_write_args(
                review_results,
                args.final_output,
                args.log_output,
                args.original,
            )
        )

    summary = {
        "review_results": review_results,
        "issues_output": args.issues_output,
    }
    if args.apply_fixes:
        summary["applied"] = True
        summary["final_output"] = args.final_output
        summary["log_output"] = args.log_output
        summary["remaining_issues_output"] = args.remaining_issues_output
        summary["consistency_decisions_output"] = args.consistency_decisions_output
    else:
        summary["applied"] = False
    print(json.dumps(summary, ensure_ascii=False))
    return summary


def main(argv=None):
    args = parse_args(argv)
    with glossary_lock.single_instance(args.lock_file):
        run_pipeline(args)


if __name__ == "__main__":
    main()
