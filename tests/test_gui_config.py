import unittest

from gui.config import get_batch_size_max


class GuiConfigTests(unittest.TestCase):
    def test_batch_size_max_can_be_configured_above_legacy_limit(self):
        config = {"BATCH_SIZE_MAX": 500}

        self.assertEqual(500, get_batch_size_max(config))

    def test_batch_size_max_keeps_existing_large_value_editable(self):
        config = {"BATCH_SIZE": 750, "BATCH_SIZE_MAX": 500}

        self.assertEqual(750, get_batch_size_max(config))


if __name__ == "__main__":
    unittest.main()
