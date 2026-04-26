import unittest

from glossary_review import extract_fix_suggestion_items


class ExtractFixSuggestionItemsTests(unittest.TestCase):
    def test_accepts_list_payload(self):
        payload = [{"korean_term": "a", "recommended_translation": "b", "reason": "x"}]
        self.assertEqual(payload, extract_fix_suggestion_items(payload))

    def test_accepts_dict_with_fixes_key(self):
        payload = {"fixes": [{"korean_term": "a", "recommended_translation": "b", "reason": "x"}]}
        self.assertEqual(payload["fixes"], extract_fix_suggestion_items(payload))

    def test_accepts_dict_with_single_list_value(self):
        payload = {
            "meta": {"source": "llm"},
            "result": [{"korean_term": "a", "recommended_translation": "b", "reason": "x"}],
        }
        self.assertEqual(payload["result"], extract_fix_suggestion_items(payload))

    def test_returns_empty_list_for_none(self):
        self.assertEqual([], extract_fix_suggestion_items(None))

    def test_rejects_dict_without_list(self):
        with self.assertRaises(ValueError):
            extract_fix_suggestion_items({"message": "not array"})


if __name__ == "__main__":
    unittest.main()
