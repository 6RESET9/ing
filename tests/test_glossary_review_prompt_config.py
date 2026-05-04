import json
import os
import shutil
import unittest
import uuid

from gui.config import load_gui_config
from glossary_review import (
    CONSISTENCY_POLICY_TEMPLATE,
    FIX_SUGGESTION_PROMPT,
    REVIEW_POLICY_TEMPLATE,
    SYSTEM_PROMPT,
    build_system_prompt,
    load_config,
    normalize_policy_text,
)


class LoadConfigPromptTests(unittest.TestCase):
    def setUp(self):
        self._tmp_dir = os.path.join(
            os.getcwd(),
            "tests",
            "_tmp_prompt_cfg",
            uuid.uuid4().hex,
        )
        os.makedirs(self._tmp_dir, exist_ok=True)
        self._cfg_path = os.path.join(self._tmp_dir, "cfg.local.json")

    def tearDown(self):
        if os.path.exists(self._tmp_dir):
            shutil.rmtree(self._tmp_dir, ignore_errors=True)

    def _write_config(self, payload):
        with open(self._cfg_path, "w", encoding="utf-8") as file_obj:
            json.dump(payload, file_obj, ensure_ascii=False, indent=2)

    def _write_review_prompt_file(self, text):
        prompt_path = os.path.join(self._tmp_dir, "校对prompt.txt")
        with open(prompt_path, "w", encoding="utf-8") as file_obj:
            file_obj.write(text)

    def _base_payload(self):
        return {
            "review_api": {
                "api_key": "k1",
                "api_key_env": "",
                "base_url": "https://example.com/v1",
                "model": "m1",
            },
            "consistency_api": {
                "api_key": "k2",
                "api_key_env": "",
                "base_url": "https://example.com/v1",
                "model": "m2",
            },
        }

    def test_uses_default_prompts_when_not_configured(self):
        payload = self._base_payload()
        self._write_config(payload)

        review_cfg = load_config(self._cfg_path, "review_api")
        consistency_cfg = load_config(self._cfg_path, "consistency_api")

        self.assertEqual(REVIEW_POLICY_TEMPLATE, review_cfg["policy"])
        self.assertEqual(CONSISTENCY_POLICY_TEMPLATE, consistency_cfg["policy"])
        self.assertEqual(SYSTEM_PROMPT, review_cfg["system_prompt"])
        self.assertEqual(FIX_SUGGESTION_PROMPT, consistency_cfg["system_prompt"])

    def test_short_policy_is_merged_with_default_template(self):
        payload = self._base_payload()
        payload["review_policy"] = "批量审查时优先使用意译，不要混用音译。"
        payload["consistency_policy"] = "简称和全称保持同一中文表达。"
        self._write_config(payload)

        review_cfg = load_config(self._cfg_path, "review_api")
        consistency_cfg = load_config(self._cfg_path, "consistency_api")

        self.assertEqual(
            f"{REVIEW_POLICY_TEMPLATE}\n\n批量审查时优先使用意译，不要混用音译。",
            review_cfg["policy"],
        )
        self.assertEqual(
            f"{CONSISTENCY_POLICY_TEMPLATE}\n\n简称和全称保持同一中文表达。",
            consistency_cfg["policy"],
        )

    def test_full_policy_kept_as_is(self):
        payload = self._base_payload()
        payload["review_policy"] = (
            "你是韩中术语审查专家。请逐条审查术语。\n审查标准按优先级排序：\n1. 角色性别校验。"
        )
        self._write_config(payload)

        review_cfg = load_config(self._cfg_path, "review_api")
        self.assertEqual(payload["review_policy"], review_cfg["policy"])

    def test_build_system_prompt_places_policy_before_fixed_rules(self):
        merged = build_system_prompt("固定输出约束", "可编辑策略")
        self.assertEqual("可编辑策略\n\n固定输出约束", merged)

    def test_normalize_policy_text_for_empty_value(self):
        normalized = normalize_policy_text("review_api", "")
        self.assertEqual(REVIEW_POLICY_TEMPLATE, normalized)

    def test_prompt_file_does_not_override_empty_review_policy(self):
        payload = self._base_payload()
        payload["review_policy"] = ""
        self._write_config(payload)
        self._write_review_prompt_file("prompt file should be ignored")

        review_cfg = load_config(self._cfg_path, "review_api")

        self.assertEqual(REVIEW_POLICY_TEMPLATE, review_cfg["policy"])

    def test_prompt_file_does_not_override_saved_review_policy(self):
        payload = self._base_payload()
        payload["review_policy"] = "keep my saved review policy"
        self._write_config(payload)
        self._write_review_prompt_file("prompt file should be ignored")

        review_cfg = load_config(self._cfg_path, "review_api")

        self.assertEqual(
            f"{REVIEW_POLICY_TEMPLATE}\n\nkeep my saved review policy",
            review_cfg["policy"],
        )

    def test_gui_config_keeps_review_policy_without_prompt_sync(self):
        payload = self._base_payload()
        payload["review_policy"] = ""
        self._write_config(payload)
        self._write_review_prompt_file("prompt file should be ignored")

        gui_cfg = load_gui_config(self._cfg_path)

        self.assertEqual("", gui_cfg["review_policy"])

    def test_loads_debug_trace_from_section_and_root(self):
        payload = self._base_payload()
        payload["enable_debug_traces"] = True
        payload["review_debug_trace"] = "_review_debug.jsonl"
        payload["consistency_debug_trace"] = "_consistency_debug.jsonl"
        self._write_config(payload)

        review_cfg = load_config(self._cfg_path, "review_api")
        consistency_cfg = load_config(self._cfg_path, "consistency_api")

        self.assertEqual("_review_debug.jsonl", review_cfg["debug_trace"])
        self.assertEqual("_consistency_debug.jsonl", consistency_cfg["debug_trace"])

    def test_section_debug_trace_overrides_root_value(self):
        payload = self._base_payload()
        payload["enable_debug_traces"] = True
        payload["review_debug_trace"] = "_review_debug.jsonl"
        payload["review_api"]["debug_trace"] = "_review_debug_custom.jsonl"
        self._write_config(payload)

        review_cfg = load_config(self._cfg_path, "review_api")
        self.assertEqual("_review_debug_custom.jsonl", review_cfg["debug_trace"])


if __name__ == "__main__":
    unittest.main()
