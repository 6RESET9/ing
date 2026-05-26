import unittest
from unittest.mock import patch

from review import api_client


class ApiClientTimeoutTests(unittest.TestCase):
    def test_call_api_with_retry_uses_configured_timeout(self):
        config = {"api_timeout": 600}
        messages = [{"role": "user", "content": "hello"}]

        with patch.object(
            api_client,
            "call_api",
            return_value={"content": "ok", "raw_content": "ok", "thoughts": ""},
        ) as mocked_call:
            response = api_client.call_api_with_retry(config, messages)

        self.assertEqual("ok", response["content"])
        mocked_call.assert_called_once_with(config, messages, timeout=600)


if __name__ == "__main__":
    unittest.main()
