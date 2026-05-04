import unittest

from glossary.core import find_consistency_issues


FULL_NAME = "\uC774\uC8FC\uC740"
FULL_NAME_ZH = "\u674E\u73E0\u6069"
SHORT_WITH_I = "\uC8FC\uC740\uC774"
SHORT_WITH_IGA = "\uC8FC\uC740\uC774\uAC00"
SHORT_WITH_INEUN = "\uC8FC\uC740\uC774\uB294"
SHORT_WITH_EUN = "\uC8FC\uC740\uC740"
SHORT_NAME_ZH = "\u5468\u6069"
OTHER_FULL_NAME = "\uAE40\uC774\uC8FC"
OTHER_FULL_NAME_ZH = "\u91D1\u6021\u73E0"
SAME_GIVEN_NAME_A = "\uAE40\uBBFC\uC218"
SAME_GIVEN_NAME_B = "\uBC15\uBBFC\uC218"
SAME_GIVEN_NAME_A_ZH = "\u91D1\u654F\u79C0"
SAME_GIVEN_NAME_B_ZH = "\u6734\u654F\u79C0"
DIRECT_SHORT = "\uACBD\uD76C"
DIRECT_SHORT_ZH = "\u666F\u7199"
DIRECT_LONG = "\uC8FC\uACBD\uD76C"
DIRECT_LONG_ZH = "\u5468\u656C\u7199"
COMMON_TERM = "\uAC00\uB2A5\uC131"
COMMON_TERM_WITH_TOPIC = "\uAC00\uB2A5\uC131\uC740"
COMMON_TERM_ZH = "\u53EF\u80FD\u6027"


def make_item(korean_term, translation, *, is_character=True):
    return {
        "korean_term": korean_term,
        "original_translation": translation,
        "recommended_translation": translation,
        "is_character": is_character,
        "should_delete": False,
    }


class FindConsistencyIssuesTests(unittest.TestCase):
    def test_reports_issue_for_character_name_variant_with_i_particle(self):
        issues = find_consistency_issues(
            [
                make_item(FULL_NAME, FULL_NAME_ZH),
                make_item(SHORT_WITH_I, SHORT_NAME_ZH),
            ]
        )

        self.assertEqual(1, len(issues))
        self.assertEqual(SHORT_WITH_I, issues[0]["short_term"])
        self.assertEqual(FULL_NAME, issues[0]["long_term"])

    def test_reports_issue_for_character_name_variant_with_case_particle(self):
        issues = find_consistency_issues(
            [
                make_item(FULL_NAME, FULL_NAME_ZH),
                make_item(SHORT_WITH_EUN, SHORT_NAME_ZH),
            ]
        )

        self.assertEqual(1, len(issues))
        self.assertEqual(SHORT_WITH_EUN, issues[0]["short_term"])
        self.assertEqual(FULL_NAME, issues[0]["long_term"])

    def test_reports_issue_for_character_name_variant_with_stacked_particles(self):
        issues = find_consistency_issues(
            [
                make_item(FULL_NAME, FULL_NAME_ZH),
                make_item(SHORT_WITH_IGA, SHORT_NAME_ZH),
            ]
        )

        self.assertEqual(1, len(issues))
        self.assertEqual(SHORT_WITH_IGA, issues[0]["short_term"])
        self.assertEqual(FULL_NAME, issues[0]["long_term"])

    def test_reports_issue_for_character_name_variant_with_sequential_particles(self):
        issues = find_consistency_issues(
            [
                make_item(FULL_NAME, FULL_NAME_ZH),
                make_item(SHORT_WITH_INEUN, SHORT_NAME_ZH),
            ]
        )

        self.assertEqual(1, len(issues))
        self.assertEqual(SHORT_WITH_INEUN, issues[0]["short_term"])
        self.assertEqual(FULL_NAME, issues[0]["long_term"])

    def test_keeps_non_character_terms_out_of_variant_matching(self):
        issues = find_consistency_issues(
            [
                make_item(COMMON_TERM, COMMON_TERM_ZH, is_character=False),
                make_item(COMMON_TERM_WITH_TOPIC, COMMON_TERM_ZH, is_character=False),
            ]
        )

        self.assertEqual([], issues)

    def test_keeps_plain_substring_detection_for_existing_character_cases(self):
        issues = find_consistency_issues(
            [
                make_item(DIRECT_SHORT, DIRECT_SHORT_ZH),
                make_item(DIRECT_LONG, DIRECT_LONG_ZH),
            ]
        )

        self.assertEqual(1, len(issues))
        self.assertEqual(DIRECT_SHORT, issues[0]["short_term"])
        self.assertEqual(DIRECT_LONG, issues[0]["long_term"])

    def test_does_not_strip_full_name_ending_with_common_syllable(self):
        issues = find_consistency_issues(
            [
                make_item(FULL_NAME, FULL_NAME_ZH),
                make_item(OTHER_FULL_NAME, OTHER_FULL_NAME_ZH),
            ]
        )

        self.assertEqual([], issues)

    def test_does_not_match_different_full_names_with_same_given_name(self):
        issues = find_consistency_issues(
            [
                make_item(SAME_GIVEN_NAME_A, SAME_GIVEN_NAME_A_ZH),
                make_item(SAME_GIVEN_NAME_B, SAME_GIVEN_NAME_B_ZH),
            ]
        )

        self.assertEqual([], issues)


if __name__ == "__main__":
    unittest.main()
