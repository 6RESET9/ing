# -*- coding: utf-8 -*-
"""Runtime log page."""

import time

from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from gui.common import CardFrame
from gui.styles import LOG_COLORS


class LogTab(QWidget):
    def __init__(self, main_window, parent=None):
        super().__init__(parent)
        self.main_window = main_window
        self._auto_scroll = True
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 16)
        layout.setSpacing(0)

        card = CardFrame()

        toolbar = QHBoxLayout()
        title = QLabel("运行日志")
        title.setObjectName("cardTitle")
        toolbar.addWidget(title)
        toolbar.addStretch()
        self.chk_scroll = QCheckBox("自动滚动")
        self.chk_scroll.setChecked(True)
        self.chk_scroll.toggled.connect(lambda v: setattr(self, "_auto_scroll", v))
        self.chk_scroll.setStyleSheet("font-size: 12px; color: #6B7280;")
        toolbar.addWidget(self.chk_scroll)
        toolbar.addSpacing(8)
        btn_clear = QPushButton("\U0001F5D1 清空")
        btn_clear.setProperty("secondary", True)
        btn_clear.setProperty("small", True)
        btn_clear.clicked.connect(self._clear_log)
        toolbar.addWidget(btn_clear)
        btn_export = QPushButton("\U0001F4E5 导出")
        btn_export.setProperty("secondary", True)
        btn_export.setProperty("small", True)
        btn_export.clicked.connect(self._export_log)
        toolbar.addWidget(btn_export)
        card.add_layout(toolbar)

        self.log_browser = QTextBrowser()
        self.log_browser.setOpenExternalLinks(False)
        self.log_browser.setMinimumHeight(450)
        card.add_widget(self.log_browser)

        layout.addWidget(card)

    def append_log(self, level, message):
        color = LOG_COLORS.get(level, LOG_COLORS["INFO"])
        ts = time.strftime("%H:%M:%S")
        tag_html = f'<span style="color:{color}; font-weight:bold;">[{level}]</span>'
        ts_html = f'<span style="color:#9CA3AF;">{ts}</span>'
        msg_html = f'<span style="color:#374151;">{message}</span>'
        self.log_browser.append(f"{tag_html} {ts_html} {msg_html}")
        if self._auto_scroll:
            sb = self.log_browser.verticalScrollBar()
            sb.setValue(sb.maximum())

    def _clear_log(self):
        self.log_browser.clear()

    def _export_log(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "导出日志", "review_log.txt", "文本文件 (*.txt)"
        )
        if path:
            with open(path, "w", encoding="utf-8") as f:
                f.write(self.log_browser.toPlainText())
            self.main_window.statusBar().showMessage(f"日志已导出到 {path}", 3000)
