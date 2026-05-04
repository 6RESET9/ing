# -*- coding: utf-8 -*-
"""Dialog for viewing and exporting consistency fix details."""

import csv

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)


class FixesDetailDialog(QDialog):
    """修正明细弹窗 — 现代表格风格。"""

    def __init__(self, items, parent=None):
        super().__init__(parent)
        self._items = list(items or [])
        self.setWindowTitle("LLM 修正明细")
        self.resize(920, 560)
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 16)
        layout.setSpacing(0)

        # 表格
        self.table = QTableWidget(len(self._items), 4, self)
        self.table.setHorizontalHeaderLabels(["术语", "原译文", "新译文", "原因"])
        self.table.verticalHeader().setVisible(False)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectItems)
        self.table.setSelectionMode(QTableWidget.SelectionMode.ExtendedSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setShowGrid(False)
        self.table.horizontalHeader().setDefaultAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )
        # 列宽可拖拽调整（类似 Excel），最后一列拉伸填满
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.horizontalHeader().setMinimumSectionSize(60)
        self.table.setColumnWidth(0, 100)   # 术语
        self.table.setColumnWidth(1, 100)   # 原译文
        self.table.setColumnWidth(2, 120)   # 新译文
        # 第 3 列（原因）自动拉伸
        self.table.verticalHeader().setDefaultSectionSize(42)

        for row, item in enumerate(self._items):
            self.table.setItem(row, 0, QTableWidgetItem(str(item.get("korean_term", ""))))
            self.table.setItem(row, 1, QTableWidgetItem(str(item.get("previous_translation", ""))))
            self.table.setItem(row, 2, QTableWidgetItem(str(item.get("recommended_translation", ""))))
            self.table.setItem(row, 3, QTableWidgetItem(str(item.get("reason", ""))))

        # Ctrl+C 复制选中单元格
        shortcut = QShortcut(QKeySequence.StandardKey.Copy, self.table)
        shortcut.activated.connect(self._copy_selection)

        layout.addWidget(self.table)

        # 底部操作栏 — 白底 + 顶边框
        footer = QWidget()
        footer.setStyleSheet(
            "background: #FFFFFF; border-top: 1px solid #E5E7EB; padding: 0;"
        )
        btn_row = QHBoxLayout(footer)
        btn_row.setContentsMargins(4, 10, 4, 4)

        btn_copy = QPushButton("\U0001F4CB 复制为TSV")
        btn_copy.setProperty("secondary", True)
        btn_copy.clicked.connect(self._copy_tsv)
        btn_export = QPushButton("\U0001F4E5 导出CSV")
        btn_export.setProperty("secondary", True)
        btn_export.clicked.connect(self._export_csv)
        btn_close = QPushButton("关闭")
        btn_close.setProperty("secondary", True)
        btn_close.clicked.connect(self.accept)

        btn_row.addWidget(btn_copy)
        btn_row.addWidget(btn_export)
        btn_row.addStretch()
        btn_row.addWidget(btn_close)
        layout.addWidget(footer)

    def _copy_tsv(self):
        lines = ["术语\t原译文\t新译文\t原因"]
        for item in self._items:
            lines.append(
                "\t".join(
                    [
                        str(item.get("korean_term", "")),
                        str(item.get("previous_translation", "")),
                        str(item.get("recommended_translation", "")),
                        str(item.get("reason", "")),
                    ]
                )
            )
        QApplication.clipboard().setText("\n".join(lines))

    def _export_csv(self):
        path, _ = QFileDialog.getSaveFileName(
            self,
            "导出修正明细",
            "fixes_summary.csv",
            "CSV 文件 (*.csv)",
        )
        if not path:
            return
        with open(path, "w", encoding="utf-8-sig", newline="") as file_obj:
            writer = csv.writer(file_obj)
            writer.writerow(["术语", "原译文", "新译文", "原因"])
            for item in self._items:
                writer.writerow(
                    [
                        item.get("korean_term", ""),
                        item.get("previous_translation", ""),
                        item.get("recommended_translation", ""),
                        item.get("reason", ""),
                    ]
                )

    def _copy_selection(self):
        """Ctrl+C: 将选中单元格按行列顺序复制为 tab 分隔文本。"""
        selection = self.table.selectedIndexes()
        if not selection:
            return
        rows = sorted(set(idx.row() for idx in selection))
        cols = sorted(set(idx.column() for idx in selection))
        lines = []
        for r in rows:
            cells = []
            for c in cols:
                item = self.table.item(r, c)
                cells.append(item.text() if item else "")
            lines.append("\t".join(cells))
        QApplication.clipboard().setText("\n".join(lines))
