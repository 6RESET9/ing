import unittest
import os
import shutil
import uuid

from gui_prompt_state import write_runtime_background
from gui_run_state import load_run_state, save_run_state, set_run_status, start_new_run
from gui_worker import (
    PipelineWorker,
    build_fixes_items,
    build_fixes_summary,
    choose_stage1_mode,
    resolve_local_artifact,
    validate_stage_options,
)


class ValidateStageOptionsTests(unittest.TestCase):
    def test_requires_at_least_one_stage(self):
        message = validate_stage_options([], retry_only=False)
        self.assertIn("至少选择一个", message)

    def test_requires_stage1_in_retry_mode(self):
        message = validate_stage_options([2], retry_only=True)
        self.assertIn("仅重跑失败条目", message)

    def test_rejects_unknown_stage_index(self):
        message = validate_stage_options([3], retry_only=False)
        self.assertIn("仅支持阶段 1 和 2", message)

    def test_allows_stage2_only(self):
        message = validate_stage_options([2], retry_only=False)
        self.assertIsNone(message)


class ResolveLocalArtifactTests(unittest.TestCase):
    def _create_workspace_tmpdir(self):
        path = os.path.join(os.getcwd(), "tests", "_tmp_worker", uuid.uuid4().hex)
        os.makedirs(path, exist_ok=True)
        return path

    def _cleanup_workspace_tmpdir(self, path):
        if os.path.exists(path):
            shutil.rmtree(path, ignore_errors=True)

    def test_finds_review_results_from_workdir(self):
        tmp_dir = self._create_workspace_tmpdir()
        try:
            review_path = os.path.join(tmp_dir, "_review_results.json")
            with open(review_path, "w", encoding="utf-8") as file_obj:
                file_obj.write("[]")
            resolved = resolve_local_artifact(tmp_dir, "review_results")
            self.assertEqual(os.path.normpath(review_path), os.path.normpath(resolved))
        finally:
            self._cleanup_workspace_tmpdir(tmp_dir)

    def test_returns_none_when_missing(self):
        tmp_dir = self._create_workspace_tmpdir()
        try:
            resolved = resolve_local_artifact(tmp_dir, "issues_output")
            self.assertIsNone(resolved)
        finally:
            self._cleanup_workspace_tmpdir(tmp_dir)


class ChooseStage1ModeTests(unittest.TestCase):
    def test_prefers_pending_entries_when_present(self):
        mode = choose_stage1_mode(
            "continue",
            retry_only=False,
            has_pending=True,
            has_failed=True,
        )
        self.assertEqual("pending", mode)

    def test_continue_mode_retries_failed_entries(self):
        mode = choose_stage1_mode(
            "continue",
            retry_only=False,
            has_pending=False,
            has_failed=True,
        )
        self.assertEqual("retry_failed", mode)

    def test_retry_only_uses_failed_entries(self):
        mode = choose_stage1_mode(
            "new",
            retry_only=True,
            has_pending=False,
            has_failed=False,
        )
        self.assertEqual("retry_failed", mode)

    def test_new_mode_without_pending_or_failed_restarts_full_stage(self):
        mode = choose_stage1_mode(
            "new",
            retry_only=False,
            has_pending=False,
            has_failed=False,
        )
        self.assertEqual("full", mode)


class ContinueRunOverridesTests(unittest.TestCase):
    def _create_workspace_tmpdir(self):
        path = os.path.join(os.getcwd(), "tests", "_tmp_worker", uuid.uuid4().hex)
        os.makedirs(path, exist_ok=True)
        return path

    def _cleanup_workspace_tmpdir(self, path):
        if os.path.exists(path):
            shutil.rmtree(path, ignore_errors=True)

    def test_continue_mode_uses_background_override(self):
        tmp_dir = self._create_workspace_tmpdir()
        try:
            state, run_id, _ = start_new_run(
                tmp_dir,
                stages=[1],
                options={
                    "mode": "new",
                    "stages": [1],
                    "background": "old_background.txt",
                    "detail": "output_detail.txt",
                    "original": "output.xlsx",
                },
            )
            set_run_status(state, run_id, "paused")
            save_run_state(tmp_dir, state)

            override_path = write_runtime_background(tmp_dir, "new background")
            worker = PipelineWorker(
                "cfg.local.json",
                tmp_dir,
                {"mode": "continue", "background_override": override_path},
            )

            context = worker._prepare_run_context()

            self.assertEqual(override_path, context["background"])
            reloaded = load_run_state(tmp_dir)
            self.assertEqual(
                override_path,
                reloaded["runs"][run_id]["options"]["background"],
            )
        finally:
            self._cleanup_workspace_tmpdir(tmp_dir)


class BuildFixesItemsTests(unittest.TestCase):
    def test_builds_summary_items(self):
        review_results = [
            {
                "korean_term": "용사",
                "original_translation": "勇士",
                "recommended_translation": "勇者",
            },
            {
                "korean_term": "마왕",
                "original_translation": "魔王",
                "recommended_translation": "魔王",
            },
        ]
        fixes = {
            "용사": ["勇者大人", "统一主角译名"],
            "마왕": ["魔王", "保持既有叫法"],
        }
        items = build_fixes_items(fixes, review_results)

        self.assertEqual(2, len(items))
        self.assertEqual("용사", items[0]["korean_term"])
        self.assertEqual("勇者大人", items[0]["recommended_translation"])
        self.assertEqual("统一主角译名", items[0]["reason"])
        self.assertEqual("勇者", items[0]["previous_translation"])

    def test_empty_fixes_returns_empty_items(self):
        items = build_fixes_items({}, [])
        self.assertEqual([], items)

    def test_empty_issues_summary_has_zero_fixes(self):
        summary = build_fixes_summary({}, [])
        self.assertEqual(0, summary["fixes_count"])
        self.assertEqual([], summary["fixes_items"])


if __name__ == "__main__":
    unittest.main()
