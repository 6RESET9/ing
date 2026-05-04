import json
import os
import shutil
import unittest
import uuid

import pandas as pd

from glossary.core import normalize_review_item
from glossary.helper import build_log_entry, write_results


class RecommendedInfoWritebackTests(unittest.TestCase):
    def _create_workspace_tmpdir(self):
        path = os.path.join(os.getcwd(), "tests", "_tmp_info_writeback", uuid.uuid4().hex)
        os.makedirs(path, exist_ok=True)
        return path

    def _cleanup_workspace_tmpdir(self, path):
        if os.path.exists(path):
            shutil.rmtree(path, ignore_errors=True)

    def test_normalize_review_item_captures_recommended_info(self):
        source_entry = {
            "korean_term": "굿펠로",
            "chinese_translation": "古德费洛",
            "category": "男性人物",
            "is_character": True,
            "context": "dummy",
        }
        model_item = {
            "recommended_translation": "",
            "recommended_info": "女性人物",
            "should_delete": False,
            "deletion_reason": "",
            "judgment_emoji": "✅",
            "justification": "性别与称呼不一致，需要修正。",
        }
        normalized = normalize_review_item(model_item, source_entry)
        self.assertEqual("女性人物", normalized.get("recommended_info"))

    def test_normalize_review_item_requires_recommended_info_for_person_entries(self):
        source_entry = {
            "korean_term": "굿펠로",
            "chinese_translation": "古德费洛",
            "category": "人物",
            "is_character": True,
            "context": "dummy",
        }
        model_item = {
            "recommended_translation": "",
            "should_delete": False,
            "deletion_reason": "",
            "judgment_emoji": "✅",
            "justification": "必须给出性别信息。",
        }
        with self.assertRaises(ValueError):
            normalize_review_item(model_item, source_entry)

    def test_normalize_review_item_ignores_recommended_info_when_not_person_or_role(self):
        source_entry = {
            "korean_term": "서울",
            "chinese_translation": "首尔",
            "category": "地点",
            "is_character": False,
            "context": "dummy",
        }
        model_item = {
            "recommended_translation": "",
            "recommended_info": "女性人物",
            "should_delete": False,
            "deletion_reason": "",
            "judgment_emoji": "✅",
            "justification": "无关字段不应写回。",
        }
        normalized = normalize_review_item(model_item, source_entry)
        self.assertEqual("", normalized.get("recommended_info"))

    def test_normalize_review_item_forces_role_suffix(self):
        source_entry = {
            "korean_term": "A",
            "chinese_translation": "A",
            "category": "角色",
            "is_character": True,
            "context": "dummy",
        }
        model_item = {
            "recommended_translation": "",
            "recommended_info": "女性人物",
            "should_delete": False,
            "deletion_reason": "",
            "judgment_emoji": "✅",
            "justification": "后缀应按输入类型统一。",
        }
        normalized = normalize_review_item(model_item, source_entry)
        self.assertEqual("女性角色", normalized.get("recommended_info"))

    def test_build_log_entry_marks_modify_when_info_changed(self):
        log_entry = build_log_entry(
            {
                "korean_term": "굿펠로",
                "original_translation": "古德费洛",
                "recommended_translation": "",
                "category": "男性人物",
                "recommended_info": "女性人物",
                "should_delete": False,
                "judgment_emoji": "✅",
                "justification": "根据上下文，该角色应为女性。",
            }
        )
        self.assertEqual("修改", log_entry["操作"])
        self.assertEqual("女性人物", log_entry["info"])
        self.assertIn("info修正", log_entry["判断依据"])

    def test_write_results_updates_info_column(self):
        tmp_dir = self._create_workspace_tmpdir()
        try:
            original_path = os.path.join(tmp_dir, "original.xlsx")
            results_path = os.path.join(tmp_dir, "results.json")
            output_path = os.path.join(tmp_dir, "output.xlsx")
            log_path = os.path.join(tmp_dir, "log.xlsx")

            pd.DataFrame(
                [
                    {
                        "src": "굿펠로",
                        "dst": "古德费洛",
                        "info": "男性人物",
                    }
                ]
            ).to_excel(original_path, index=False)

            with open(results_path, "w", encoding="utf-8") as file_obj:
                json.dump(
                    [
                        {
                            "korean_term": "굿펠로",
                            "original_translation": "古德费洛",
                            "recommended_translation": "",
                            "category": "男性人物",
                            "recommended_info": "女性人物",
                            "is_character": True,
                            "should_delete": False,
                            "deletion_reason": "",
                            "judgment_emoji": "✅",
                            "justification": "根据上下文，该角色应为女性。",
                        }
                    ],
                    file_obj,
                    ensure_ascii=False,
                    indent=2,
                )

            write_results(results_path, output_path, log_path, original_path, merge=False)

            out_df = pd.read_excel(output_path, engine="openpyxl")
            self.assertEqual("女性人物", out_df.iloc[0]["info"])

            self.assertTrue(os.path.exists(log_path))
            log_df = pd.read_excel(log_path, engine="openpyxl")
            self.assertEqual("女性人物", log_df.iloc[0]["info"])
            self.assertEqual("修改", log_df.iloc[0]["操作"])
        finally:
            self._cleanup_workspace_tmpdir(tmp_dir)


if __name__ == "__main__":
    unittest.main()
