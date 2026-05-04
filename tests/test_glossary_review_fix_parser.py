import unittest

from glossary_review import (
    extract_fix_suggestion_items,
    filter_conflicting_fix_suggestions,
    filter_consistency_fix_suggestions,
)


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

    def test_filters_suggestions_that_keep_pair_inconsistent(self):
        review_results = [
            {
                "korean_term": "마리우스 의원",
                "recommended_translation": "马里乌斯议员",
                "original_translation": "马里乌斯议员",
                "is_character": True,
                "should_delete": False,
            },
            {
                "korean_term": "마르키우스 마리우스 의원",
                "recommended_translation": "马尔基乌斯·马略议员",
                "original_translation": "马尔基乌斯·马略议员",
                "is_character": True,
                "should_delete": False,
            },
        ]
        issues = [
            {
                "short_term": "마리우스 의원",
                "short_translation": "马里乌斯议员",
                "long_term": "마르키우스 마리우스 의원",
                "long_translation": "马尔基乌斯·马略议员",
            }
        ]
        suggestions = {
            "마리우스 의원": [
                "马里乌斯议员",
                "为与长词条中的全称保持名称翻译一致，不应单独将简称译为马略。",
            ],
            "마르키우스 마리우스 의원": [
                "马尔基乌斯·马略议员",
                "为与简称马略保持一致，统一角色译名。",
            ],
        }

        filtered = filter_conflicting_fix_suggestions(suggestions, review_results, issues)

        self.assertEqual({}, filtered)

    def test_keeps_suggestions_that_make_pair_consistent(self):
        review_results = [
            {
                "korean_term": "마리우스 의원",
                "recommended_translation": "马里乌斯议员",
                "original_translation": "马里乌斯议员",
                "is_character": True,
                "should_delete": False,
            },
            {
                "korean_term": "마르키우스 마리우스 의원",
                "recommended_translation": "马尔基乌斯·马略议员",
                "original_translation": "马尔基乌斯·马略议员",
                "is_character": True,
                "should_delete": False,
            },
        ]
        issues = [
            {
                "short_term": "마리우스 의원",
                "short_translation": "马里乌斯议员",
                "long_term": "마르키우스 마리우스 의원",
                "long_translation": "马尔基乌斯·马略议员",
            }
        ]
        suggestions = {
            "마리우스 의원": ["马略议员", "统一简称"],
            "마르키우스 마리우스 의원": ["马尔基乌斯·马略议员", "统一全称"],
        }

        filtered = filter_conflicting_fix_suggestions(suggestions, review_results, issues)

        self.assertEqual(suggestions, filtered)

    def test_filters_partial_group_suggestions_even_when_pair_would_pass(self):
        review_results = [
            {
                "korean_term": "short",
                "recommended_translation": "Short Old",
                "original_translation": "Short Old",
                "is_character": True,
                "should_delete": False,
            },
            {
                "korean_term": "long short",
                "recommended_translation": "Long Old",
                "original_translation": "Long Old",
                "is_character": True,
                "should_delete": False,
            },
        ]
        issues = [
            {
                "short_term": "short",
                "short_translation": "Short Old",
                "long_term": "long short",
                "long_translation": "Long Old",
            }
        ]
        suggestions = {
            "short": ["Long", "single-sided change"],
        }

        filtered = filter_conflicting_fix_suggestions(suggestions, review_results, issues)

        self.assertEqual({}, filtered)

    def test_filter_result_keeps_rejected_fix_details_for_manual_review(self):
        review_results = [
            {
                "korean_term": "short",
                "recommended_translation": "Short Old",
                "original_translation": "Short Old",
                "is_character": True,
                "should_delete": False,
            },
            {
                "korean_term": "long short",
                "recommended_translation": "Long Old",
                "original_translation": "Long Old",
                "is_character": True,
                "should_delete": False,
            },
        ]
        issues = [
            {
                "short_term": "short",
                "short_translation": "Short Old",
                "long_term": "long short",
                "long_translation": "Long Old",
            }
        ]
        suggestions = {"short": ["Long", "single-sided change"]}

        result = filter_consistency_fix_suggestions(suggestions, review_results, issues)

        self.assertEqual({}, result["accepted"])
        self.assertEqual(1, len(result["rejected"]))
        self.assertEqual("short", result["rejected"][0]["korean_term"])
        self.assertEqual("Short Old", result["rejected"][0]["previous_translation"])
        self.assertEqual("Long", result["rejected"][0]["recommended_translation"])
        self.assertIn("未给出整组一致方案", result["rejected"][0]["reason"])


if __name__ == "__main__":
    unittest.main()
