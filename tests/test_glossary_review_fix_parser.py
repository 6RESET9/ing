import json
import unittest
from unittest.mock import patch

from glossary_review import (
    build_consistency_clusters,
    extract_consistency_decision_items,
    extract_fix_suggestion_items,
    filter_conflicting_fix_suggestions,
    filter_consistency_fix_suggestions,
    normalize_consistency_decisions,
    suggest_consistency_fixes,
    summarize_consistency_decisions,
)


class ExtractFixSuggestionItemsTests(unittest.TestCase):
    def test_accepts_list_payload(self):
        payload = [{"korean_term": "a", "recommended_translation": "b", "reason": "x"}]
        self.assertEqual(payload, extract_fix_suggestion_items(payload))

    def test_accepts_dict_with_fixes_key(self):
        payload = {"fixes": [{"korean_term": "a", "recommended_translation": "b", "reason": "x"}]}
        self.assertEqual(payload["fixes"], extract_fix_suggestion_items(payload))

    def test_accepts_pair_decision_array(self):
        payload = [
            {"short_term": "a", "long_term": "ab", "decision": "no_change"},
            {"short_term": "b", "long_term": "ab", "decision": "fix", "fixes": {}},
        ]

        self.assertEqual(payload, extract_consistency_decision_items(payload))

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

    def test_groups_shared_terms_into_consistency_cluster(self):
        review_results = [
            {
                "korean_term": "신성",
                "recommended_translation": "神圣力",
                "original_translation": "神性",
                "context_excerpt": "uses divine power",
            },
            {
                "korean_term": "포인트",
                "recommended_translation": "积分",
                "original_translation": "点数",
                "context_excerpt": "spend points",
            },
            {
                "korean_term": "신성 포인트",
                "recommended_translation": "神圣点数",
                "original_translation": "神圣点数",
                "context_excerpt": "earn divine points",
            },
        ]
        issues = [
            {
                "short_term": "신성",
                "short_translation": "神圣力",
                "long_term": "신성 포인트",
                "long_translation": "神圣点数",
            },
            {
                "short_term": "포인트",
                "short_translation": "积分",
                "long_term": "신성 포인트",
                "long_translation": "神圣点数",
            },
        ]

        clusters = build_consistency_clusters(issues, review_results)

        self.assertEqual(1, len(clusters))
        self.assertEqual(["신성", "신성 포인트", "포인트"], clusters[0]["group_terms"])
        self.assertEqual(2, len(clusters[0]["pairs"]))
        self.assertEqual("earn divine points", clusters[0]["entries"]["신성 포인트"]["context_excerpt"])

    def test_decisions_allow_one_pair_to_fix_and_another_to_no_change(self):
        review_results = [
            {
                "korean_term": "신성",
                "recommended_translation": "神圣力",
                "original_translation": "神性",
                "is_character": False,
                "should_delete": False,
            },
            {
                "korean_term": "포인트",
                "recommended_translation": "积分",
                "original_translation": "点数",
                "is_character": False,
                "should_delete": False,
            },
            {
                "korean_term": "신성 포인트",
                "recommended_translation": "神圣点数",
                "original_translation": "神圣点数",
                "is_character": False,
                "should_delete": False,
            },
        ]
        issues = [
            {
                "short_term": "신성",
                "short_translation": "神圣力",
                "long_term": "신성 포인트",
                "long_translation": "神圣点数",
            },
            {
                "short_term": "포인트",
                "short_translation": "积分",
                "long_term": "신성 포인트",
                "long_translation": "神圣点数",
            },
        ]
        raw_decisions = [
            {
                "short_term": "신성",
                "long_term": "신성 포인트",
                "decision": "no_change",
                "reason": "신성 指神圣力，신성 포인트 是货币名，不要求包含。",
            },
            {
                "short_term": "포인트",
                "long_term": "신성 포인트",
                "decision": "fix",
                "fixes": {
                    "포인트": ["积分", "基础货币译名"],
                    "신성 포인트": ["神圣积分", "与 포인트 保持一致"],
                },
                "reason": "포인트 作为基础词，应在 신성 포인트 中保持一致。",
            },
        ]

        decisions = normalize_consistency_decisions(raw_decisions, issues, review_results)
        summary = summarize_consistency_decisions(decisions, review_results)

        self.assertEqual(
            {
                "포인트": ["积分", "基础货币译名"],
                "신성 포인트": ["神圣积分", "与 포인트 保持一致"],
            },
            summary["fixes"],
        )
        self.assertEqual([], summary["manual_review_items"])
        self.assertEqual(2, len(summary["decisions"]))
        self.assertEqual("no_change", summary["decisions"][0]["decision"])
        self.assertEqual("fix", summary["decisions"][1]["decision"])

    def test_fix_decision_accepts_single_term_when_pair_becomes_consistent(self):
        review_results = [
            {
                "korean_term": "유상",
                "recommended_translation": "有相",
                "original_translation": "有相",
                "is_character": True,
                "should_delete": False,
            },
            {
                "korean_term": "김유상",
                "recommended_translation": "金有尚",
                "original_translation": "金有尚",
                "is_character": True,
                "should_delete": False,
            },
        ]
        issues = [
            {
                "short_term": "유상",
                "short_translation": "有相",
                "long_term": "김유상",
                "long_translation": "金有尚",
            }
        ]
        raw_decisions = [
            {
                "short_term": "유상",
                "long_term": "김유상",
                "decision": "fix",
                "reason": "与全称保持用字。",
                "fixes": {
                    "유상": ["有尚", "与全称金有尚保持用字"],
                },
            }
        ]

        decisions = normalize_consistency_decisions(raw_decisions, issues, review_results)
        summary = summarize_consistency_decisions(decisions, review_results)

        self.assertEqual({"유상": ["有尚", "与全称金有尚保持用字"]}, summary["fixes"])
        self.assertEqual([], summary["manual_review_items"])

    def test_suggest_consistency_batches_by_cluster_and_returns_decisions(self):
        review_results = [
            {
                "korean_term": "신성",
                "recommended_translation": "神圣力",
                "original_translation": "神性",
            },
            {
                "korean_term": "포인트",
                "recommended_translation": "积分",
                "original_translation": "点数",
            },
            {
                "korean_term": "신성 포인트",
                "recommended_translation": "神圣点数",
                "original_translation": "神圣点数",
            },
        ]
        issues = [
            {
                "short_term": "신성",
                "short_translation": "神圣力",
                "long_term": "신성 포인트",
                "long_translation": "神圣点数",
            },
            {
                "short_term": "포인트",
                "short_translation": "积分",
                "long_term": "신성 포인트",
                "long_translation": "神圣点数",
            },
        ]
        response = [
            {
                "short_term": "신성",
                "long_term": "신성 포인트",
                "decision": "no_change",
                "reason": "신성 指神圣力，组合词可以保留。",
            },
            {
                "short_term": "포인트",
                "long_term": "신성 포인트",
                "decision": "fix",
                "fixes": {
                    "포인트": ["积分", "基础货币译名"],
                    "신성 포인트": ["神圣积分", "与 포인트 保持一致"],
                },
                "reason": "포인트 作为基础词，应在组合词中保持一致。",
            },
        ]

        with patch("glossary_review.call_api_with_retry") as mocked_call:
            mocked_call.return_value = {
                "content": json.dumps(response, ensure_ascii=False),
                "raw_content": json.dumps(response, ensure_ascii=False),
                "thoughts": "",
            }
            result = suggest_consistency_fixes(
                {"system_prompt": "", "policy": ""},
                review_results,
                issues,
                "background",
                batch_size=1,
            )

        self.assertEqual(1, mocked_call.call_count)
        user_message = mocked_call.call_args[0][1][1]["content"]
        self.assertIn("group_terms", user_message)
        self.assertIn("pairs", user_message)
        self.assertEqual(
            {
                "포인트": ["积分", "基础货币译名"],
                "신성 포인트": ["神圣积分", "与 포인트 保持一致"],
            },
            result["fixes"],
        )
        self.assertEqual(2, len(result["decisions"]))
        self.assertEqual([], result["manual_review_items"])


if __name__ == "__main__":
    unittest.main()
