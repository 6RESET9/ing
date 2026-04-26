import unittest

from glossary_helper import build_log_entry


class BuildLogEntryTests(unittest.TestCase):
    def test_delete_entry_includes_info_column(self):
        entry = build_log_entry(
            {
                "korean_term": "공주",
                "original_translation": "公主",
                "recommended_translation": "",
                "category": "女性人物",
                "should_delete": True,
                "deletion_reason": "通用词汇",
                "judgment_emoji": "🗑️",
                "justification": "不是术语",
            }
        )

        self.assertEqual("女性人物", entry["info"])
        self.assertEqual("删除", entry["操作"])
        self.assertEqual("通用词汇: 不是术语", entry["判断依据"])

    def test_keep_or_modify_entry_includes_info_column(self):
        entry = build_log_entry(
            {
                "korean_term": "각인",
                "original_translation": "刻印",
                "recommended_translation": "标记",
                "category": "Omegaverse设定",
                "should_delete": False,
                "judgment_emoji": "⚠️",
                "justification": "语义更贴合设定",
            }
        )

        self.assertEqual("Omegaverse设定", entry["info"])
        self.assertEqual("修改", entry["操作"])
        self.assertEqual("标记", entry["新译文"])


if __name__ == "__main__":
    unittest.main()
