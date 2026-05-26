import json
import os
import shutil
import unittest
import uuid

from glossary_review import load_config


class LoadConfigApiFormatTests(unittest.TestCase):
    def setUp(self):
        self._tmp_dir = os.path.join(
            os.getcwd(),
            "tests",
            "_tmp_api_format_cfg",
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

    def test_defaults_to_openai_when_api_format_missing(self):
        payload = {
            "review_api": {
                "api_key": "k1",
                "api_key_env": "",
                "base_url": "https://example.com/v1",
                "model": "m1",
            }
        }
        self._write_config(payload)

        review_cfg = load_config(self._cfg_path, "review_api")

        self.assertEqual("openai", review_cfg["api_format"])

    def test_inferrs_gemini_for_v1beta_base_url(self):
        payload = {
            "consistency_api": {
                "api_key": "k2",
                "api_key_env": "",
                "base_url": "https://example.com/v1beta",
                "model": "gemini-2.5-pro",
            }
        }
        self._write_config(payload)

        consistency_cfg = load_config(self._cfg_path, "consistency_api")

        self.assertEqual("gemini", consistency_cfg["api_format"])
        self.assertEqual("", consistency_cfg["debug_text_trace"])

    def test_defaults_review_text_trace_file(self):
        payload = {
            "review_api": {
                "api_key": "k1",
                "api_key_env": "",
                "base_url": "https://example.com/v1",
                "model": "m1",
            }
        }
        self._write_config(payload)

        review_cfg = load_config(self._cfg_path, "review_api")

        self.assertEqual("", review_cfg["debug_text_trace"])

    def test_copies_shared_api_timeout_to_section_config(self):
        payload = {
            "API_TIMEOUT": 600,
            "review_api": {
                "api_key": "k1",
                "api_key_env": "",
                "base_url": "https://example.com/v1",
                "model": "m1",
            },
        }
        self._write_config(payload)

        review_cfg = load_config(self._cfg_path, "review_api")

        self.assertEqual(600, review_cfg["API_TIMEOUT"])


if __name__ == "__main__":
    unittest.main()
