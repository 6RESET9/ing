import unittest

from glossary_review import format_debug_trace_entry


class DebugTraceFormattingTests(unittest.TestCase):
    def test_formats_consistency_batch_for_text_trace(self):
        payload = {
            "time": "2026-04-19 10:00:00",
            "stage": "consistency",
            "event": "batch_success",
            "offset": 0,
            "issue_payload": [
                {
                    "short_term": "A",
                    "long_term": "AB",
                    "short_entry": {
                        "recommended_translation": "Alpha",
                        "context": "short context",
                    },
                    "long_entry": {
                        "recommended_translation": "Alpha Beta",
                        "context": "long context",
                    },
                }
            ],
            "normalized_suggestions": {"A": ["Alpha", "Keep one naming scheme."]},
            "thoughts": "The short term should follow the long term.",
            "raw_response": '[{"korean_term":"A","recommended_translation":"Alpha","reason":"Keep one naming scheme."}]',
        }

        text = format_debug_trace_entry(payload)

        self.assertIn("Stage: consistency", text)
        self.assertIn("Short term: A", text)
        self.assertIn("Short translation: Alpha", text)
        self.assertIn("Long translation: Alpha Beta", text)
        self.assertIn("Thoughts:", text)
        self.assertIn("Keep one naming scheme.", text)
        self.assertIn("Raw response:", text)


if __name__ == "__main__":
    unittest.main()
