import unittest

from glossary_review import (
    FIX_SUGGESTION_PROMPT,
    filter_legacy_consistency_fix_suggestions,
    normalize_consistency_decisions,
    summarize_consistency_decisions,
)


class PairDecisionRuleTests(unittest.TestCase):
    def test_prompt_says_fixes_only_need_changed_terms(self):
        self.assertIn("只写需要修改的韩语术语", FIX_SUGGESTION_PROMPT)

    def test_conflicting_pair_decisions_do_not_auto_apply_same_term(self):
        review_results = [
            {
                "korean_term": "유상",
                "recommended_translation": "有相",
                "original_translation": "有相",
            },
            {
                "korean_term": "김유상",
                "recommended_translation": "金有尚",
                "original_translation": "金有尚",
            },
            {
                "korean_term": "유상씨",
                "recommended_translation": "刘有翔氏",
                "original_translation": "刘有翔氏",
            },
        ]
        issues = [
            {
                "short_term": "유상",
                "short_translation": "有相",
                "long_term": "김유상",
                "long_translation": "金有尚",
            },
            {
                "short_term": "유상",
                "short_translation": "有相",
                "long_term": "유상씨",
                "long_translation": "刘有翔氏",
            },
        ]
        raw_decisions = [
            {
                "short_term": "유상",
                "long_term": "김유상",
                "decision": "fix",
                "reason": "与金有尚保持用字。",
                "fixes": {"유상": ["有尚", "匹配金有尚"]},
            },
            {
                "short_term": "유상",
                "long_term": "유상씨",
                "decision": "fix",
                "reason": "与刘有翔氏保持用字。",
                "fixes": {"유상": ["有翔", "匹配刘有翔氏"]},
            },
        ]

        decisions = normalize_consistency_decisions(raw_decisions, issues, review_results)
        summary = summarize_consistency_decisions(decisions, review_results)

        self.assertEqual({}, summary["fixes"])
        self.assertEqual(2, len(summary["manual_review_items"]))
        self.assertTrue(
            all("同一术语出现不同修正建议" in item["reason"] for item in summary["manual_review_items"])
        )

    def test_legacy_filter_keeps_old_complete_pair_requirement(self):
        review_results = [
            {
                "korean_term": "short",
                "recommended_translation": "Short Old",
                "original_translation": "Short Old",
            },
            {
                "korean_term": "long short",
                "recommended_translation": "Long Old",
                "original_translation": "Long Old",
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

        result = filter_legacy_consistency_fix_suggestions(
            {"short": ["Long", "single-sided change"]}, review_results, issues
        )

        self.assertEqual({}, result["accepted"])
        self.assertEqual(1, len(result["rejected"]))
        self.assertIn("未给出整组一致方案", result["rejected"][0]["reason"])

    def test_pair_rejection_reason_includes_translation_difference(self):
        review_results = [
            {
                "korean_term": "모토릭스 프리모",
                "recommended_translation": "莫托里克斯·普里莫",
                "original_translation": "摩托瑞克斯普里莫",
            },
            {
                "korean_term": "로즈 모토릭스 프리모 레이싱",
                "recommended_translation": "罗斯摩托瑞克斯普里莫车队",
                "original_translation": "罗斯摩托瑞克斯普里莫车队",
            },
        ]
        issues = [
            {
                "short_term": "모토릭스 프리모",
                "short_translation": "莫托里克斯·普里莫",
                "long_term": "로즈 모토릭스 프리모 레이싱",
                "long_translation": "罗斯摩托瑞克斯普里莫车队",
            }
        ]
        raw_decisions = [
            {
                "short_term": "모토릭스 프리모",
                "long_term": "로즈 모토릭스 프리모 레이싱",
                "decision": "fix",
                "reason": "统一选字：莫托里克斯",
                "fixes": {
                    "로즈 모토릭스 프리모 레이싱": [
                        "罗斯莫托里克斯普里莫车队",
                        "统一选字：莫托里克斯",
                    ]
                },
            }
        ]

        decisions = normalize_consistency_decisions(raw_decisions, issues, review_results)
        summary = summarize_consistency_decisions(decisions, review_results)

        self.assertEqual({}, summary["fixes"])
        reason = summary["manual_review_items"][0]["reason"]
        self.assertIn("自动修正后仍不满足子串检查", reason)
        self.assertIn("莫托里克斯·普里莫", reason)
        self.assertIn("罗斯莫托里克斯普里莫车队", reason)
        self.assertIn("差异点是中点", reason)


if __name__ == "__main__":
    unittest.main()
