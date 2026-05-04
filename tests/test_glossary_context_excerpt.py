import unittest

from glossary.core import CONTEXT_EXCERPT_LIMIT, normalize_review_item
from glossary_review import build_issue_payload


class ContextExcerptTests(unittest.TestCase):
    def test_normalize_review_item_keeps_short_context_excerpt(self):
        source_entry = {
            "korean_term": "A",
            "chinese_translation": "Alpha",
            "category": "\u5730\u70B9",
            "is_character": False,
            "context": "x" * (CONTEXT_EXCERPT_LIMIT + 25),
        }
        model_item = {
            "recommended_translation": "Alpha",
            "should_delete": False,
            "deletion_reason": "",
            "judgment_emoji": "\u2705",
            "justification": "keep",
        }

        normalized = normalize_review_item(model_item, source_entry)

        self.assertEqual("x" * CONTEXT_EXCERPT_LIMIT, normalized.get("context_excerpt"))

    def test_build_issue_payload_exposes_context_excerpt_for_llm(self):
        issues = [
            {
                "short_term": "A",
                "short_translation": "Alpha",
                "short_is_character": True,
                "long_term": "AB",
                "long_translation": "Alpha Beta",
                "long_is_character": True,
                "problem": "Alpha not in Alpha Beta",
            }
        ]
        review_results = [
            {
                "korean_term": "A",
                "recommended_translation": "Alpha",
                "context_excerpt": "short context",
            },
            {
                "korean_term": "AB",
                "recommended_translation": "Alpha Beta",
                "context_excerpt": "long context",
            },
        ]

        payload = build_issue_payload(issues, review_results)

        self.assertEqual("short context", payload[0]["short_context"])
        self.assertEqual("long context", payload[0]["long_context"])
        self.assertEqual("short context", payload[0]["short_entry"]["context_excerpt"])
        self.assertEqual("long context", payload[0]["long_entry"]["context_excerpt"])


if __name__ == "__main__":
    unittest.main()
