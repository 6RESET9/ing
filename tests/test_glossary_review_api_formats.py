import json
import unittest

from glossary_review import (
    build_api_request,
    extract_response_bundle,
    normalize_api_format,
)


class ApiFormatHelpersTests(unittest.TestCase):
    def test_normalize_api_format_defaults_to_openai(self):
        self.assertEqual("openai", normalize_api_format(""))
        self.assertEqual("openai", normalize_api_format(None))
        self.assertEqual("openai", normalize_api_format("unknown"))

    def test_build_api_request_for_gemini_native_format(self):
        config = {
            "api_format": "gemini",
            "base_url": "https://example.com/v1beta",
            "model": "gemini-2.5-pro",
            "api_key": "secret",
        }
        messages = [
            {"role": "system", "content": "system rules"},
            {"role": "user", "content": "hello"},
        ]

        request = build_api_request(config, messages)
        body = json.loads(request["data"].decode("utf-8"))

        self.assertEqual(
            "https://example.com/v1beta/models/gemini-2.5-pro:generateContent",
            request["url"],
        )
        self.assertEqual("secret", request["headers"]["x-goog-api-key"])
        self.assertEqual("system rules", body["systemInstruction"]["parts"][0]["text"])
        self.assertEqual("user", body["contents"][0]["role"])
        self.assertEqual("hello", body["contents"][0]["parts"][0]["text"])
        self.assertEqual(True, body["generationConfig"]["thinkingConfig"]["includeThoughts"])

    def test_extract_response_bundle_reads_gemini_text_and_thoughts(self):
        payload = {
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {"thought": True, "text": "Need to keep names aligned."},
                            {
                                "text": '[{"korean_term":"A","recommended_translation":"B","reason":"Consistency"}]'
                            },
                        ]
                    }
                }
            ]
        }

        bundle = extract_response_bundle(payload, "gemini")

        self.assertEqual(
            '[{"korean_term":"A","recommended_translation":"B","reason":"Consistency"}]',
            bundle["content"],
        )
        self.assertEqual("Need to keep names aligned.", bundle["thoughts"])


if __name__ == "__main__":
    unittest.main()
