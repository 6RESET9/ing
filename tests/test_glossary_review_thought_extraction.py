import unittest

from glossary_review import split_inline_thoughts


class SplitInlineThoughtsTests(unittest.TestCase):
    def test_extracts_thinking_before_translation_block(self):
        content = "Thinking:\nNeed to keep the tone natural.\n\nTranslation:\n最终译文"
        thoughts, remaining = split_inline_thoughts(content)

        self.assertEqual("Need to keep the tone natural.", thoughts)
        self.assertEqual("最终译文", remaining)

    def test_extracts_thinking_before_json_block(self):
        content = 'Thinking:\nNeed to normalize names.\n\n[{"korean_term":"A"}]'
        thoughts, remaining = split_inline_thoughts(content)

        self.assertEqual("Need to normalize names.", thoughts)
        self.assertEqual('[{"korean_term":"A"}]', remaining)


if __name__ == "__main__":
    unittest.main()
