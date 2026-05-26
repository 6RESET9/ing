import os
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from gui.fixes_dialog import FixesDetailDialog, write_items_xlsx


class FixesDetailDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_cell_detail_shows_selected_cell_text(self):
        dialog = FixesDetailDialog(
            [
                {
                    "term_group": "A, AB",
                    "pair": "A / AB",
                    "previous_translation": "Alpha / A Beta",
                    "recommended_translation": "AB: Alpha Beta",
                    "reason": "自动修正后仍不满足子串检查：这里是一段很长的说明。",
                }
            ]
        )

        dialog.table.setCurrentCell(0, 4)
        QApplication.processEvents()

        self.assertEqual(
            "自动修正后仍不满足子串检查：这里是一段很长的说明。",
            dialog.cell_detail.toPlainText(),
        )

    def test_copy_single_cell_copies_only_that_cell(self):
        dialog = FixesDetailDialog(
            [
                {
                    "korean_term": "term",
                    "previous_translation": "old",
                    "recommended_translation": "new",
                    "reason": "cell reason",
                }
            ]
        )

        dialog.table.setCurrentCell(0, 3)
        dialog._copy_selection()

        self.assertEqual("cell reason", QApplication.clipboard().text())

    def test_write_items_xlsx_creates_file(self):
        fd, path = tempfile.mkstemp(suffix=".xlsx")
        os.close(fd)
        os.remove(path)
        try:
            write_items_xlsx(
                path,
                [("korean_term", "术语"), ("reason", "原因")],
                [{"korean_term": "term", "reason": "reason"}],
            )

            self.assertTrue(os.path.exists(path))
            self.assertGreater(os.path.getsize(path), 0)
        finally:
            if os.path.exists(path):
                os.remove(path)


if __name__ == "__main__":
    unittest.main()
