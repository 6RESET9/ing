import json
import os
import shutil
import unittest
import uuid

from gui.prompt_state import (
    RUNTIME_BACKGROUND_REL_PATH,
    get_background_draft,
    set_background_draft,
    write_runtime_background,
)


class GuiPromptStateTests(unittest.TestCase):
    def setUp(self):
        self._tmp_dir = os.path.join(
            os.getcwd(),
            "tests",
            "_tmp_prompt_state",
            uuid.uuid4().hex,
        )
        os.makedirs(self._tmp_dir, exist_ok=True)

    def tearDown(self):
        if os.path.exists(self._tmp_dir):
            shutil.rmtree(self._tmp_dir, ignore_errors=True)

    def test_stores_draft_per_workdir(self):
        config = {}
        work_dir = os.path.join(self._tmp_dir, "work")

        set_background_draft(config, work_dir, "draft text")

        self.assertEqual("draft text", get_background_draft(config, work_dir))
        self.assertEqual("", get_background_draft(config, os.path.join(self._tmp_dir, "other")))

    def test_writes_runtime_background_file(self):
        relative_path = write_runtime_background(self._tmp_dir, "runtime background")
        absolute_path = os.path.join(self._tmp_dir, relative_path)

        self.assertEqual(RUNTIME_BACKGROUND_REL_PATH, relative_path)
        self.assertTrue(os.path.exists(absolute_path))
        with open(absolute_path, "r", encoding="utf-8") as file_obj:
            self.assertEqual("runtime background", file_obj.read())


if __name__ == "__main__":
    unittest.main()
