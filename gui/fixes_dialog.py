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
    QTextEdit,
    QVBoxLayout,
    QWidget,
)
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font


class FixesDetailDialog(QDialog):
    """修正明细弹窗 — 现代表格风格。"""

    def __init__(self, items, parent=None):
        super().__init__(parent)
        self._items = list(items or [])
        self._columns = _columns_for_items(self._items)
        self.setWindowTitle("LLM 修正明细")
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, True)
        self.resize(1200, 720)
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 16)
        layout.setSpacing(0)

        # 表格
        self.table = QTableWidget(len(self._items), len(self._columns), self)
        self.table.setHorizontalHeaderLabels([label for _, label in self._columns])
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
        for index, (key, _) in enumerate(self._columns[:-1]):
            self.table.setColumnWidth(index, _column_width(key))
        # 最后一列自动拉伸
        self.table.verticalHeader().setDefaultSectionSize(42)

        for row, item in enumerate(self._items):
            for col, (key, _) in enumerate(self._columns):
                self.table.setItem(row, col, QTableWidgetItem(_item_text(item, key)))
        self.table.currentCellChanged.connect(self._update_cell_detail)
        self.table.itemDoubleClicked.connect(self._open_cell_detail)

        # Ctrl+C 复制选中单元格
        shortcut = QShortcut(QKeySequence.StandardKey.Copy, self.table)
        shortcut.activated.connect(self._copy_selection)

        layout.addWidget(self.table, 1)

        self.cell_detail = QTextEdit(self)
        self.cell_detail.setReadOnly(True)
        self.cell_detail.setMinimumHeight(96)
        self.cell_detail.setPlaceholderText("选中单元格后显示完整内容")
        self.cell_detail.setStyleSheet(
            "QTextEdit { border: 1px solid #D1D5DB; border-radius: 6px; padding: 8px; }"
        )
        layout.addWidget(self.cell_detail)
        self._update_cell_detail(self.table.currentRow(), self.table.currentColumn(), -1, -1)

        # 底部操作栏 — 白底 + 顶边框
        footer = QWidget()
        footer.setStyleSheet(
            "background: #FFFFFF; border-top: 1px solid #E5E7EB; padding: 0;"
        )
        btn_row = QHBoxLayout(footer)
        btn_row.setContentsMargins(4, 10, 4, 4)

        btn_copy = QPushButton("复制为TSV")
        btn_copy.setProperty("secondary", True)
        btn_copy.clicked.connect(self._copy_tsv)
        btn_export = QPushButton("导出CSV")
        btn_export.setProperty("secondary", True)
        btn_export.clicked.connect(self._export_csv)
        btn_export_xlsx = QPushButton("导出XLSX")
        btn_export_xlsx.setProperty("secondary", True)
        btn_export_xlsx.clicked.connect(self._export_xlsx)
        btn_close = QPushButton("关闭")
        btn_close.setProperty("secondary", True)
        btn_close.clicked.connect(self.accept)

        btn_row.addWidget(btn_copy)
        btn_row.addWidget(btn_export)
        btn_row.addWidget(btn_export_xlsx)
        btn_row.addStretch()
        btn_row.addWidget(btn_close)
        layout.addWidget(footer)

    def _update_cell_detail(self, row, column, previous_row, previous_column):
        item = self.table.item(row, column) if row >= 0 and column >= 0 else None
        self.cell_detail.setPlainText(item.text() if item else "")

    def _open_cell_detail(self, item):
        if not item:
            return
        dialog = _CellTextDialog(item.text(), self)
        dialog.exec()

    def _copy_tsv(self):
        lines = ["\t".join(label for _, label in self._columns)]
        for item in self._items:
            lines.append("\t".join(_item_text(item, key) for key, _ in self._columns))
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
            writer.writerow([label for _, label in self._columns])
            for item in self._items:
                writer.writerow([_item_text(item, key) for key, _ in self._columns])

    def _export_xlsx(self):
        path, _ = QFileDialog.getSaveFileName(
            self,
            "导出修正明细",
            _xlsx_default_name(self._items),
            "Excel 文件 (*.xlsx)",
        )
        if path:
            write_items_xlsx(path, self._columns, self._items)

    def _copy_selection(self):
        """Ctrl+C: 将选中单元格按行列顺序复制为 tab 分隔文本。"""
        selection = self.table.selectedIndexes()
        if not selection:
            return
        if len(selection) == 1:
            item = self.table.item(selection[0].row(), selection[0].column())
            QApplication.clipboard().setText(item.text() if item else "")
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


class _CellTextDialog(QDialog):
    def __init__(self, text, parent=None):
        super().__init__(parent)
        self.setWindowTitle("单元格内容")
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, True)
        self.resize(720, 420)
        layout = QVBoxLayout(self)
        self.text_edit = QTextEdit(self)
        self.text_edit.setReadOnly(True)
        self.text_edit.setPlainText(text)
        layout.addWidget(self.text_edit)
        row = QHBoxLayout()
        btn_copy = QPushButton("复制")
        btn_copy.clicked.connect(self._copy_text)
        btn_close = QPushButton("关闭")
        btn_close.clicked.connect(self.accept)
        row.addStretch()
        row.addWidget(btn_copy)
        row.addWidget(btn_close)
        layout.addLayout(row)

    def _copy_text(self):
        QApplication.clipboard().setText(self.text_edit.toPlainText())


def _xlsx_default_name(items):
    if any(isinstance(item, dict) and (item.get("term_group") or item.get("pair")) for item in items or []):
        return "manual_review_items.xlsx"
    return "fixes_summary.xlsx"


def write_items_xlsx(path, columns, items):
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Items"
    sheet.append([label for _, label in columns])
    for cell in sheet[1]:
        cell.font = Font(bold=True)
        cell.alignment = Alignment(wrap_text=True, vertical="top")
    for item in items:
        sheet.append([_item_text(item, key) for key, _ in columns])
    for row in sheet.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")
    for index, (key, label) in enumerate(columns, start=1):
        width = max(len(label) + 2, min(max(_column_width(key) // 8, 12), 48))
        sheet.column_dimensions[sheet.cell(row=1, column=index).column_letter].width = width
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    workbook.save(path)


def _columns_for_items(items):
    if any(
        isinstance(item, dict) and (item.get("term_group") or item.get("pair"))
        for item in items or []
    ):
        return [
            ("term_group", "术语组"),
            ("pair", "问题 pair"),
            ("previous_translation", "原译文"),
            ("recommended_translation", "建议译文"),
            ("reason", "原因"),
        ]
    return [
        ("korean_term", "术语"),
        ("previous_translation", "原译文"),
        ("recommended_translation", "新译文"),
        ("reason", "原因"),
    ]


def _column_width(key):
    return {
        "term_group": 160,
        "pair": 180,
        "korean_term": 100,
        "previous_translation": 120,
        "recommended_translation": 140,
    }.get(key, 120)


def _item_text(item, key):
    if not isinstance(item, dict):
        return ""
    value = item.get(key, "")
    if isinstance(value, list):
        return ", ".join(str(part) for part in value)
    return str(value)
