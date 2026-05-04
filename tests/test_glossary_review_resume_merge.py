import json
import os
import shutil
import unittest
import uuid
from argparse import Namespace
from unittest.mock import patch

import glossary_review


class RunReviewResumeMergeTests(unittest.TestCase):
    def _create_workspace_tmpdir(self):
        path = os.path.join(
            os.getcwd(),
            "tests",
            "_tmp_review_resume",
            uuid.uuid4().hex,
        )
        os.makedirs(path, exist_ok=True)
        return path

    def _cleanup_workspace_tmpdir(self, path):
        if os.path.exists(path):
            shutil.rmtree(path, ignore_errors=True)

    def test_pending_entries_resume_merges_previous_results(self):
        tmp_dir = self._create_workspace_tmpdir()
        try:
            background_path = os.path.join(tmp_dir, "background.txt")
            pending_path = os.path.join(tmp_dir, "_pending_entries.json")
            output_path = os.path.join(tmp_dir, "_review_results.json")

            with open(background_path, "w", encoding="utf-8") as file_obj:
                file_obj.write("dummy background")
            with open(
                pending_path,
                "w",
                encoding="utf-8",
            ) as file_obj:
                json.dump(
                    [
                        {
                            "korean_term": "新词",
                            "chinese_translation": "新译",
                            "category": "地点",
                            "is_character": False,
                            "context": "dummy",
                        }
                    ],
                    file_obj,
                    ensure_ascii=False,
                    indent=2,
                )
            with open(output_path, "w", encoding="utf-8") as file_obj:
                json.dump(
                    [
                        {
                            "korean_term": "旧词",
                            "recommended_translation": "旧译",
                        }
                    ],
                    file_obj,
                    ensure_ascii=False,
                    indent=2,
                )

            args = Namespace(
                config="cfg.local.json",
                detail=None,
                retry_failed=None,
                pending_entries=pending_path,
                background=background_path,
                output=output_path,
                base_results=output_path,
                offset=0,
                limit=None,
            )

            def fake_review_batch(
                batch,
                start_index,
                novel_background,
                config,
                batch_index,
                total_batches,
                max_attempts=glossary_review.REVIEW_BATCH_MAX_ATTEMPTS,
                trace_writer=None,
            ):
                self.assertEqual("新词", batch[0]["korean_term"])
                self.assertEqual("dummy background", novel_background)
                return [
                    (
                        start_index,
                        [
                            {
                                "korean_term": "新词",
                                "recommended_translation": "新译",
                            }
                        ],
                    )
                ], []

            with patch.object(
                glossary_review,
                "load_config",
                return_value={"batch_size": 1, "max_workers": 1},
            ), patch.object(
                glossary_review,
                "review_batch",
                side_effect=fake_review_batch,
            ):
                glossary_review.run_review(args)

            with open(output_path, "r", encoding="utf-8") as file_obj:
                merged = json.load(file_obj)

            self.assertEqual(["旧词", "新词"], [item["korean_term"] for item in merged])
        finally:
            self._cleanup_workspace_tmpdir(tmp_dir)

    def test_retry_failed_resume_merges_previous_results(self):
        tmp_dir = self._create_workspace_tmpdir()
        try:
            background_path = os.path.join(tmp_dir, "background.txt")
            retry_failed_path = os.path.join(tmp_dir, "_failed_entries_retry_input.json")
            output_path = os.path.join(tmp_dir, "_review_results_retry.json")

            with open(background_path, "w", encoding="utf-8") as file_obj:
                file_obj.write("dummy background")
            with open(retry_failed_path, "w", encoding="utf-8") as file_obj:
                json.dump(
                    [
                        {
                            "korean_term": "再次失败条目",
                            "chinese_translation": "新译名",
                            "category": "地点",
                            "is_character": False,
                            "context": "dummy",
                        }
                    ],
                    file_obj,
                    ensure_ascii=False,
                    indent=2,
                )
            with open(output_path, "w", encoding="utf-8") as file_obj:
                json.dump(
                    [
                        {
                            "korean_term": "首次成功条目",
                            "recommended_translation": "旧译名",
                        }
                    ],
                    file_obj,
                    ensure_ascii=False,
                    indent=2,
                )

            args = Namespace(
                config="cfg.local.json",
                detail=None,
                retry_failed=retry_failed_path,
                pending_entries=None,
                background=background_path,
                output=output_path,
                base_results=output_path,
                offset=0,
                limit=None,
            )

            def fake_review_batch(
                batch,
                start_index,
                novel_background,
                config,
                batch_index,
                total_batches,
                max_attempts=glossary_review.REVIEW_BATCH_MAX_ATTEMPTS,
                trace_writer=None,
            ):
                self.assertEqual("再次失败条目", batch[0]["korean_term"])
                self.assertEqual("dummy background", novel_background)
                return [
                    (
                        start_index,
                        [
                            {
                                "korean_term": "再次失败条目",
                                "recommended_translation": "新译名",
                            }
                        ],
                    )
                ], []

            with patch.object(
                glossary_review,
                "load_config",
                return_value={"batch_size": 1, "max_workers": 1},
            ), patch.object(
                glossary_review,
                "review_batch",
                side_effect=fake_review_batch,
            ):
                glossary_review.run_review(args)

            with open(output_path, "r", encoding="utf-8") as file_obj:
                merged = json.load(file_obj)

            self.assertEqual(
                ["首次成功条目", "再次失败条目"],
                [item["korean_term"] for item in merged],
            )
        finally:
            self._cleanup_workspace_tmpdir(tmp_dir)


if __name__ == "__main__":
    unittest.main()
