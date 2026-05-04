import unittest

from glossary.core import find_consistency_issues
from glossary_review import apply_fix_suggestions_to_review_results


class ApplyFixSuggestionsToReviewResultsTests(unittest.TestCase):
    def test_recheck_still_reports_conflict_when_short_form_changes_wrong_way(self):
        review_results = [
            {
                "korean_term": "마리우스 의원",
                "recommended_translation": "马略议员",
                "original_translation": "马略议员",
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
        fixes = {
            "마리우스 의원": ["马里乌斯议员", "错误示例"],
        }

        updated = apply_fix_suggestions_to_review_results(review_results, fixes)
        issues = find_consistency_issues(updated)

        self.assertTrue(issues)
        self.assertEqual("마리우스 의원", issues[0]["short_term"])
        self.assertEqual("마르키우스 마리우스 의원", issues[0]["long_term"])

    def test_recheck_works_for_non_person_proper_noun(self):
        review_results = [
            {
                "korean_term": "에덴 공화국",
                "recommended_translation": "伊甸共和国",
                "original_translation": "伊甸共和国",
                "is_character": False,
                "should_delete": False,
            },
            {
                "korean_term": "에덴 공화국의 의원",
                "recommended_translation": "伊甸共和国议员",
                "original_translation": "伊甸共和国议员",
                "is_character": False,
                "should_delete": False,
            },
        ]
        fixes = {
            "에덴 공화국": ["伊甸国", "错误示例"],
        }

        updated = apply_fix_suggestions_to_review_results(review_results, fixes)
        issues = find_consistency_issues(updated)

        self.assertTrue(issues)
        self.assertEqual("에덴 공화국", issues[0]["short_term"])
        self.assertEqual("에덴 공화국의 의원", issues[0]["long_term"])


if __name__ == "__main__":
    unittest.main()
