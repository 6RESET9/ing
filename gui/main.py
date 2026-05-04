# -*- coding: utf-8 -*-
"""韩中术语校对工具 — 桌面 GUI 入口（左侧栏布局 v2）。"""

import ctypes
import os
import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)
from PySide6.QtGui import QFont, QIcon, QPixmap

from gui.config import get_config_path
from gui.styles import MAIN_STYLE
from gui.tabs import LogTab, PromptTab, ReviewTab, SettingsTab

WINDOWS_APP_ID = "paogay.pgreviewer.v2"


def _set_windows_app_id():
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(WINDOWS_APP_ID)
    except Exception:
        pass


def _make_scroll_page(widget):
    """将 widget 包裹在 QScrollArea 中，用于可滚动的页面。"""
    scroll = QScrollArea()
    scroll.setWidget(widget)
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QScrollArea.Shape.NoFrame)
    return scroll


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("PG REVIEWER — 韩中术语校对工具 v2.0")
        self.setMinimumSize(900, 650)
        self.resize(1050, 740)

        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        icon_path = os.path.join(base_dir, "paogay.ico")
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))

        # --- 中心布局：侧边栏 + 内容区 ---
        central = QWidget()
        central.setObjectName("centralWidget")
        self.setCentralWidget(central)
        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # --- 左侧栏 ---
        sidebar = QWidget()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(190)
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(0, 0, 0, 0)
        sidebar_layout.setSpacing(0)

        # Logo + 品牌名
        brand_container = QWidget()
        brand_layout = QVBoxLayout(brand_container)
        brand_layout.setContentsMargins(16, 20, 16, 12)
        brand_layout.setSpacing(8)
        brand_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        logo_path = os.path.join(base_dir, "logo_48.png")
        if os.path.exists(logo_path):
            logo_label = QLabel()
            logo_pixmap = QPixmap(logo_path)
            logo_label.setPixmap(logo_pixmap)
            logo_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            brand_layout.addWidget(logo_label)

        brand_name = QLabel("PG REVIEWER")
        brand_name.setObjectName("brandName")
        brand_name.setAlignment(Qt.AlignmentFlag.AlignCenter)
        brand_layout.addWidget(brand_name)

        sidebar_layout.addWidget(brand_container)

        # 导航列表
        self.nav_list = QListWidget()
        self.nav_list.setObjectName("navList")
        nav_items = [
            "\u2699  设置",       # ⚙
            "\u270F  提示词",    # ✏
            "\u25B6  校对",      # ▶
            "\u2630  日志",      # ☰
        ]
        for item_text in nav_items:
            self.nav_list.addItem(item_text)
        self.nav_list.setCurrentRow(2)  # 默认选中"校对"
        self.nav_list.currentRowChanged.connect(self._on_nav_changed)
        sidebar_layout.addWidget(self.nav_list)

        # 弹性空间 + 版本号在底部
        sidebar_layout.addStretch()
        version = QLabel("v2.0")
        version.setObjectName("appVersion")
        sidebar_layout.addWidget(version)

        main_layout.addWidget(sidebar)

        # --- 右侧内容区 ---
        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(16, 16, 16, 0)
        right_layout.setSpacing(10)

        # Header 横幅
        header = QFrame()
        header.setObjectName("headerBanner")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(28, 22, 28, 22)
        header_layout.setSpacing(12)

        header_left = QVBoxLayout()
        header_left.setSpacing(6)

        badge = QLabel("GLOSSARY REVIEW TOOL")
        badge.setObjectName("headerBadge")
        badge.setFixedWidth(badge.fontMetrics().horizontalAdvance(badge.text()) + 28)
        header_left.addWidget(badge)

        h_title = QLabel("PG Reviewer")
        h_title.setObjectName("headerTitle")
        header_left.addWidget(h_title)

        h_sub = QLabel("LLM审查韩中术语的校对工具")
        h_sub.setObjectName("headerSubtitle")
        header_left.addWidget(h_sub)

        header_layout.addLayout(header_left)
        header_layout.addStretch()

        right_layout.addWidget(header)

        # 页面堆栈
        self.stack = QStackedWidget()

        # 创建各 Tab（注意顺序：settings 最先，因为其他 tab 依赖它）
        self.settings_tab = SettingsTab(self)
        self.log_tab = LogTab(self)
        self.prompt_tab = PromptTab(self)
        self.review_tab = ReviewTab(self)

        self.stack.addWidget(_make_scroll_page(self.settings_tab))
        self.stack.addWidget(_make_scroll_page(self.prompt_tab))
        self.stack.addWidget(_make_scroll_page(self.review_tab))
        self.stack.addWidget(self.log_tab)  # 日志页自带滚动，不需要外层包裹

        self.stack.setCurrentIndex(2)  # 默认显示"校对"
        right_layout.addWidget(self.stack)
        main_layout.addWidget(right_panel)

        # 状态栏
        self.statusBar().showMessage("就绪")

        # 初始检测文件（现在在设置页）
        self.settings_tab.check_files()

    def _on_nav_changed(self, index):
        self.stack.setCurrentIndex(index)

    def get_config_path(self):
        return get_config_path()

    def closeEvent(self, event):
        worker = getattr(self.review_tab, "_worker", None)
        if worker and worker.isRunning():
            reply = QMessageBox.question(
                self,
                "确认退出",
                "后台任务仍在运行，确定要退出吗？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if reply == QMessageBox.StandardButton.No:
                event.ignore()
                return
            worker.request_stop()
            worker.wait(5000)
        event.accept()


def main():
    _set_windows_app_id()
    app = QApplication(sys.argv)
    app.setFont(QFont("Segoe UI", 12))
    app.setStyleSheet(MAIN_STYLE)
    app.setApplicationName("PG Reviewer")

    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    icon_path = os.path.join(base_dir, "paogay.ico")
    if os.path.exists(icon_path):
        app.setWindowIcon(QIcon(icon_path))

    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
