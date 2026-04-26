# -*- coding: utf-8 -*-
"""四个页面 UI — 卡片风格布局（v2 Stepper 版）。"""

import csv
import os
import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QGridLayout,
    QHeaderView,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from gui_config import load_gui_config, save_gui_config
from gui_prompt_state import (
    get_background_draft,
    set_background_draft,
    write_runtime_background,
)
from gui_styles import LOG_COLORS
from gui_widgets import WheelLockedPlainTextEdit
from glossary_review import (
    CONSISTENCY_POLICY_TEMPLATE,
    REVIEW_POLICY_TEMPLATE,
    normalize_policy_text,
)


# ---------------------------------------------------------------------------
# 公共组件
# ---------------------------------------------------------------------------
class CardFrame(QFrame):
    """带圆角、柔和阴影的卡片容器。"""

    def __init__(self, title="", parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(20, 18, 20, 18)
        self._layout.setSpacing(10)

        if title:
            lbl = QLabel(title)
            lbl.setObjectName("cardTitle")
            self._layout.addWidget(lbl)

        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(18)
        shadow.setOffset(0, 2)
        shadow.setColor(QColor(0, 0, 0, 12))
        self.setGraphicsEffect(shadow)

    def add_widget(self, widget):
        self._layout.addWidget(widget)

    def add_layout(self, layout):
        self._layout.addLayout(layout)


def _field_label(text):
    """灰色小号字段标签。"""
    lbl = QLabel(text)
    lbl.setObjectName("fieldLabel")
    return lbl


def _section_title(text):
    """区段加粗标题。"""
    lbl = QLabel(text)
    lbl.setObjectName("sectionTitle")
    return lbl


def _separator():
    """水平分隔线。"""
    line = QFrame()
    line.setObjectName("separator")
    line.setFrameShape(QFrame.Shape.HLine)
    line.setFrameShadow(QFrame.Shadow.Plain)
    line.setFixedHeight(1)
    return line


def _card_buttons(save_slot, reset_slot):
    """卡片底部右对齐的 [重置] [保存] 按钮行。"""
    row = QHBoxLayout()
    row.addStretch()
    btn_reset = QPushButton("重置")
    btn_reset.setProperty("ghost", True)
    btn_reset.setProperty("small", True)
    btn_reset.clicked.connect(reset_slot)
    btn_save = QPushButton("\U0001F4BE 保存")
    btn_save.setProperty("small", True)
    btn_save.clicked.connect(save_slot)
    row.addWidget(btn_reset)
    row.addWidget(btn_save)
    return row


# ---------------------------------------------------------------------------
# Stepper 步骤条
# ---------------------------------------------------------------------------
class StepperWidget(QWidget):
    """两阶段流水线步骤条，支持点击切换选中状态。"""

    _CIRCLE_STYLES = {
        "pending": "background:#E5E7EB; color:#9CA3AF;",
        "selected": "background:#6366F1; color:#FFFFFF;",
        "active": "background:#4F46E5; color:#FFFFFF;",
        "completed": "background:#10B981; color:#FFFFFF;",
    }

    def __init__(self, parent=None):
        super().__init__(parent)
        self._stages = [
            {"key": 1, "label": "批量审查", "selected": True, "status": "pending"},
            {"key": 2, "label": "一致性校对", "selected": True, "status": "pending"},
        ]
        self._circles = []
        self._labels = []
        self._connectors = []
        self._interactive = True
        self._build_ui()
        self._refresh()

    def _build_ui(self):
        grid = QGridLayout(self)
        grid.setContentsMargins(8, 12, 8, 8)
        grid.setHorizontalSpacing(0)
        grid.setVerticalSpacing(6)

        col = 0
        for i, stage in enumerate(self._stages):
            circle = QLabel(str(stage["key"]))
            circle.setFixedSize(32, 32)
            circle.setAlignment(Qt.AlignmentFlag.AlignCenter)
            circle.setCursor(Qt.CursorShape.PointingHandCursor)
            circle.mousePressEvent = lambda e, idx=i: self._on_click(idx)
            self._circles.append(circle)

            label = QLabel(stage["label"])
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._labels.append(label)

            grid.addWidget(circle, 0, col, Qt.AlignmentFlag.AlignCenter)
            grid.addWidget(label, 1, col, Qt.AlignmentFlag.AlignCenter)
            col += 1

            if i < len(self._stages):
                conn = QWidget()
                conn.setFixedHeight(2)
                conn.setMinimumWidth(40)
                self._connectors.append(conn)
                grid.addWidget(conn, 0, col, Qt.AlignmentFlag.AlignVCenter)
                grid.setColumnStretch(col, 1)
                col += 1

        self._done_circle = QLabel("✓")
        self._done_circle.setFixedSize(32, 32)
        self._done_circle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._done_label = QLabel("完成")
        self._done_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        grid.addWidget(self._done_circle, 0, col, Qt.AlignmentFlag.AlignCenter)
        grid.addWidget(self._done_label, 1, col, Qt.AlignmentFlag.AlignCenter)

    def _on_click(self, idx):
        if not self._interactive:
            return
        self._stages[idx]["selected"] = not self._stages[idx]["selected"]
        self._refresh()

    def set_interactive(self, enabled):
        self._interactive = enabled
        cursor = Qt.CursorShape.PointingHandCursor if enabled else Qt.CursorShape.ArrowCursor
        for c in self._circles:
            c.setCursor(cursor)

    def get_selected_stages(self):
        return [s["key"] for s in self._stages if s["selected"]]

    def set_stage_status(self, stage_key, status):
        for s in self._stages:
            if s["key"] == stage_key:
                s["status"] = status
                break
        self._refresh()

    def get_stage_status(self, stage_key):
        for stage in self._stages:
            if stage["key"] == stage_key:
                return stage["status"]
        return "pending"

    def set_selected_stages(self, selected_stages):
        selected = set(selected_stages or [])
        for s in self._stages:
            s["selected"] = s["key"] in selected
        self._refresh()

    def reset(self, keep_selection=False):
        for s in self._stages:
            s["status"] = "pending"
            if not keep_selection:
                s["selected"] = True
        self._refresh()

    def _circle_qss(self, variant):
        base = self._CIRCLE_STYLES.get(variant, self._CIRCLE_STYLES["pending"])
        return f"border-radius:16px; font-size:14px; font-weight:bold; {base}"

    def _refresh(self):
        for i, stage in enumerate(self._stages):
            st = stage["status"]
            sel = stage["selected"]
            if st == "completed":
                self._circles[i].setText("✓")
                self._circles[i].setStyleSheet(self._circle_qss("completed"))
                self._labels[i].setStyleSheet("font-size:13px; color:#10B981; font-weight:bold;")
            elif st == "active":
                self._circles[i].setText(str(stage["key"]))
                self._circles[i].setStyleSheet(self._circle_qss("active"))
                self._labels[i].setStyleSheet("font-size:13px; color:#4F46E5; font-weight:bold;")
            elif sel:
                self._circles[i].setText(str(stage["key"]))
                self._circles[i].setStyleSheet(self._circle_qss("selected"))
                self._labels[i].setStyleSheet("font-size:13px; color:#1F2937;")
            else:
                self._circles[i].setText(str(stage["key"]))
                self._circles[i].setStyleSheet(self._circle_qss("pending"))
                self._labels[i].setStyleSheet("font-size:13px; color:#9CA3AF;")

        for i, conn in enumerate(self._connectors):
            if i < len(self._stages) and self._stages[i]["status"] == "completed":
                conn.setStyleSheet("background:#10B981;")
            else:
                conn.setStyleSheet("background:#D1D5DB;")

        all_done = all(s["status"] == "completed" for s in self._stages)
        if all_done:
            self._done_circle.setStyleSheet(self._circle_qss("completed"))
            self._done_label.setStyleSheet("font-size:13px; color:#10B981; font-weight:bold;")
        else:
            self._done_circle.setStyleSheet(self._circle_qss("pending"))
            self._done_label.setStyleSheet("font-size:13px; color:#9CA3AF;")


# =========================================================================
# 页面 1: 设置
# =========================================================================
class SettingsTab(QWidget):
    def __init__(self, main_window, parent=None):
        super().__init__(parent)
        self.main_window = main_window
        self._test_worker_r = None
        self._test_worker_c = None
        self._build_ui()
        self.load_config()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 16)
        layout.setSpacing(16)

        # ===== 大模型 API 配置（合并两组） =====
        card_api = CardFrame("大模型 API 配置")

        # -- 审查 API --
        card_api.add_widget(_section_title("审查 API (review_api)"))
        grid_r = QGridLayout()
        grid_r.setHorizontalSpacing(8)
        grid_r.setVerticalSpacing(8)
        self.review_key = QLineEdit()
        self.review_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.review_key.setPlaceholderText("输入 API Key")
        self.review_url = QLineEdit()
        self.review_url.setPlaceholderText("如 https://api.openai.com/v1")
        self.review_format = QComboBox()
        self.review_format.addItem("OpenAI", "openai")
        self.review_format.addItem("Gemini", "gemini")
        self.review_model = QLineEdit()
        self.review_model.setPlaceholderText("模型名称")
        self.btn_toggle_r = QPushButton("\U0001F441 显示")
        self.btn_toggle_r.setFixedWidth(80)
        self.btn_toggle_r.setProperty("secondary", True)
        self.btn_toggle_r.setProperty("small", True)
        self.btn_toggle_r.clicked.connect(
            lambda: self._toggle_echo(self.review_key, self.btn_toggle_r)
        )
        self.btn_test_r = QPushButton("测试")
        self.btn_test_r.setFixedWidth(60)
        self.btn_test_r.setProperty("secondary", True)
        self.btn_test_r.setProperty("small", True)
        self.btn_test_r.clicked.connect(lambda: self._test_api("review_api"))
        self.lbl_test_r = QLabel("")
        self.lbl_test_r.setFixedWidth(70)

        grid_r.addWidget(_field_label("API Key"), 0, 0)
        grid_r.addWidget(self.review_key, 0, 1)
        grid_r.addWidget(self.btn_toggle_r, 0, 2)
        grid_r.addWidget(self.btn_test_r, 0, 3)
        grid_r.addWidget(self.lbl_test_r, 0, 4)
        grid_r.addWidget(_field_label("Base URL"), 1, 0)
        grid_r.addWidget(self.review_url, 1, 1, 1, 4)
        grid_r.addWidget(_field_label("接口格式"), 2, 0)
        grid_r.addWidget(self.review_format, 2, 1, 1, 4)
        grid_r.addWidget(_field_label("Model"), 3, 0)
        grid_r.addWidget(self.review_model, 3, 1, 1, 4)
        card_api.add_layout(grid_r)

        card_api.add_widget(_separator())

        # -- 一致性 API --
        card_api.add_widget(_section_title("一致性 API (consistency_api)"))
        grid_c = QGridLayout()
        grid_c.setHorizontalSpacing(8)
        grid_c.setVerticalSpacing(8)
        self.consist_key = QLineEdit()
        self.consist_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.consist_key.setPlaceholderText("输入 API Key")
        self.consist_url = QLineEdit()
        self.consist_url.setPlaceholderText("如 https://api.openai.com/v1")
        self.consist_format = QComboBox()
        self.consist_format.addItem("OpenAI", "openai")
        self.consist_format.addItem("Gemini", "gemini")
        self.consist_model = QLineEdit()
        self.consist_model.setPlaceholderText("模型名称")
        self.btn_toggle_c = QPushButton("\U0001F441 显示")
        self.btn_toggle_c.setFixedWidth(80)
        self.btn_toggle_c.setProperty("secondary", True)
        self.btn_toggle_c.setProperty("small", True)
        self.btn_toggle_c.clicked.connect(
            lambda: self._toggle_echo(self.consist_key, self.btn_toggle_c)
        )
        self.btn_test_c = QPushButton("测试")
        self.btn_test_c.setFixedWidth(60)
        self.btn_test_c.setProperty("secondary", True)
        self.btn_test_c.setProperty("small", True)
        self.btn_test_c.clicked.connect(lambda: self._test_api("consistency_api"))
        self.lbl_test_c = QLabel("")
        self.lbl_test_c.setFixedWidth(70)

        grid_c.addWidget(_field_label("API Key"), 0, 0)
        grid_c.addWidget(self.consist_key, 0, 1)
        grid_c.addWidget(self.btn_toggle_c, 0, 2)
        grid_c.addWidget(self.btn_test_c, 0, 3)
        grid_c.addWidget(self.lbl_test_c, 0, 4)
        grid_c.addWidget(_field_label("Base URL"), 1, 0)
        grid_c.addWidget(self.consist_url, 1, 1, 1, 4)
        grid_c.addWidget(_field_label("接口格式"), 2, 0)
        grid_c.addWidget(self.consist_format, 2, 1, 1, 4)
        grid_c.addWidget(_field_label("Model"), 3, 0)
        grid_c.addWidget(self.consist_model, 3, 1, 1, 4)
        card_api.add_layout(grid_c)

        card_api.add_layout(_card_buttons(self._save_api, self._reset_api))
        layout.addWidget(card_api)

        # ===== 并发控制 =====
        card_w = CardFrame("并发控制")
        row_w = QHBoxLayout()
        row_w.addWidget(QLabel("并发线程数"))
        self.max_workers = QSpinBox()
        self.max_workers.setRange(1, 20)
        self.max_workers.setValue(2)
        self.max_workers.setFixedWidth(80)
        row_w.addWidget(self.max_workers)
        row_w.addSpacing(32)
        row_w.addWidget(QLabel("每批条目数"))
        self.batch_size = QSpinBox()
        self.batch_size.setRange(1, 50)
        self.batch_size.setValue(5)
        self.batch_size.setFixedWidth(80)
        row_w.addWidget(self.batch_size)
        row_w.addStretch()
        card_w.add_layout(row_w)
        card_w.add_layout(_card_buttons(self._save_concurrency, self._reset_concurrency))
        layout.addWidget(card_w)

        # ===== 工作目录 + 文件检测 =====
        card_d = CardFrame("工作目录")
        desc = QLabel("包含 output_detail.txt、简介.txt、output.xlsx 的目录")
        desc.setObjectName("cardDesc")
        card_d.add_widget(desc)

        row_d = QHBoxLayout()
        self.work_dir = QLineEdit()
        self.work_dir.setPlaceholderText("点击浏览选择目录...")
        row_d.addWidget(self.work_dir)
        btn_browse = QPushButton("\U0001F4C2 浏览")
        btn_browse.setProperty("secondary", True)
        btn_browse.clicked.connect(self._browse_dir)
        row_d.addWidget(btn_browse)
        card_d.add_layout(row_d)

        # 文件检测区
        card_d.add_widget(_separator())
        grid_f = QGridLayout()
        grid_f.setHorizontalSpacing(16)
        grid_f.setVerticalSpacing(6)
        self.lbl_detail_status = QLabel("--")
        self.lbl_original_status = QLabel("--")
        self.lbl_background_status = QLabel("--")
        self.lbl_count = QLabel("条目总数: --")

        grid_f.addWidget(_field_label("术语详情"), 0, 0)
        grid_f.addWidget(QLabel("output_detail.txt"), 0, 1)
        grid_f.addWidget(self.lbl_detail_status, 0, 2)
        grid_f.addWidget(_field_label("原始 Excel"), 1, 0)
        grid_f.addWidget(QLabel("output.xlsx"), 1, 1)
        grid_f.addWidget(self.lbl_original_status, 1, 2)
        grid_f.addWidget(_field_label("简介文件"), 2, 0)
        grid_f.addWidget(QLabel("简介.txt"), 2, 1)
        grid_f.addWidget(self.lbl_background_status, 2, 2)
        grid_f.addWidget(self.lbl_count, 3, 0, 1, 2)

        btn_refresh = QPushButton("\U0001F504 刷新检测")
        btn_refresh.setProperty("secondary", True)
        btn_refresh.setProperty("small", True)
        btn_refresh.clicked.connect(self.check_files)
        grid_f.addWidget(btn_refresh, 3, 2, Qt.AlignmentFlag.AlignRight)
        card_d.add_layout(grid_f)

        card_d.add_layout(_card_buttons(self._save_workdir, self._reset_workdir))
        layout.addWidget(card_d)

        layout.addStretch()

    # -- 辅助 --
    def _toggle_echo(self, line_edit, button):
        if line_edit.echoMode() == QLineEdit.EchoMode.Password:
            line_edit.setEchoMode(QLineEdit.EchoMode.Normal)
            button.setText("\U0001F441 隐藏")
        else:
            line_edit.setEchoMode(QLineEdit.EchoMode.Password)
            button.setText("\U0001F441 显示")

    def _set_api_format_combo(self, combo_box, value):
        api_format = str(value or "").strip().lower() or "openai"
        index = combo_box.findData(api_format)
        combo_box.setCurrentIndex(index if index >= 0 else 0)

    def _browse_dir(self):
        d = QFileDialog.getExistingDirectory(self, "选择工作目录", self.work_dir.text())
        if d:
            self.work_dir.setText(d)
            self.check_files()

    # -- 文件检测 --
    def check_files(self):
        work_dir = self.get_work_dir()
        if not work_dir or not os.path.isdir(work_dir):
            for lbl in (self.lbl_detail_status, self.lbl_original_status, self.lbl_background_status):
                lbl.setText("未设置工作目录")
                lbl.setStyleSheet("color: #9CA3AF;")
            self.lbl_count.setText("条目总数: --")
            return

        for name, lbl in [
            ("output_detail.txt", self.lbl_detail_status),
            ("output.xlsx", self.lbl_original_status),
            ("简介.txt", self.lbl_background_status),
        ]:
            exists = os.path.exists(os.path.join(work_dir, name))
            lbl.setText("已找到" if exists else "未找到")
            lbl.setStyleSheet(
                "color: #10B981; font-weight: bold;"
                if exists
                else "color: #EF4444; font-weight: bold;"
            )

        detail_path = os.path.join(work_dir, "output_detail.txt")
        if os.path.exists(detail_path):
            with open(detail_path, "r", encoding="utf-8") as f:
                count = f.read().count("原文：")
            self.lbl_count.setText(f"条目总数: {count} 条")
        else:
            self.lbl_count.setText("条目总数: --")

    # -- API 测试 --
    def _test_api(self, section):
        self._save_api()
        from gui_worker import ConnectionTestWorker

        if section == "review_api":
            btn, lbl = self.btn_test_r, self.lbl_test_r
        else:
            btn, lbl = self.btn_test_c, self.lbl_test_c

        btn.setEnabled(False)
        btn.setText("...")
        lbl.setText("")

        worker = ConnectionTestWorker(self.main_window.get_config_path(), section)
        worker.test_result.connect(
            lambda ok, msg, b=btn, l=lbl: self._on_api_test_result(ok, msg, b, l)
        )
        worker.start()

        if section == "review_api":
            self._test_worker_r = worker
        else:
            self._test_worker_c = worker

    def _on_api_test_result(self, success, message, btn, lbl):
        btn.setEnabled(True)
        btn.setText("测试")
        if success:
            lbl.setText("✓ 成功")
            lbl.setStyleSheet("color: #10B981; font-size: 13px; font-weight: bold;")
        else:
            lbl.setText("✗ 失败")
            lbl.setStyleSheet("color: #EF4444; font-size: 13px; font-weight: bold;")
            lbl.setToolTip(message)

    # -- 每卡片独立保存/重置 --
    def _save_api(self):
        cfg = load_gui_config()
        cfg["review_api"] = {
            "api_key": self.review_key.text().strip(),
            "api_key_env": cfg.get("review_api", {}).get("api_key_env", ""),
            "api_format": self.review_format.currentData(),
            "base_url": self.review_url.text().strip(),
            "model": self.review_model.text().strip(),
        }
        cfg["consistency_api"] = {
            "api_key": self.consist_key.text().strip(),
            "api_key_env": cfg.get("consistency_api", {}).get("api_key_env", ""),
            "api_format": self.consist_format.currentData(),
            "base_url": self.consist_url.text().strip(),
            "model": self.consist_model.text().strip(),
        }
        save_gui_config(cfg)
        self.main_window.statusBar().showMessage("API 配置已保存", 3000)

    def _reset_api(self):
        cfg = load_gui_config()
        ra = cfg.get("review_api", {})
        self.review_key.setText(ra.get("api_key", ""))
        self.review_url.setText(ra.get("base_url", ""))
        self._set_api_format_combo(self.review_format, ra.get("api_format", "openai"))
        self.review_model.setText(ra.get("model", ""))
        ca = cfg.get("consistency_api", {})
        self.consist_key.setText(ca.get("api_key", ""))
        self.consist_url.setText(ca.get("base_url", ""))
        self._set_api_format_combo(self.consist_format, ca.get("api_format", "openai"))
        self.consist_model.setText(ca.get("model", ""))
        self.main_window.statusBar().showMessage("API 配置已重置", 3000)

    def _save_concurrency(self):
        cfg = load_gui_config()
        cfg["MAX_WORKERS"] = self.max_workers.value()
        cfg["BATCH_SIZE"] = self.batch_size.value()
        save_gui_config(cfg)
        self.main_window.statusBar().showMessage("并发配置已保存", 3000)

    def _reset_concurrency(self):
        cfg = load_gui_config()
        self.max_workers.setValue(int(cfg.get("MAX_WORKERS", 2)))
        self.batch_size.setValue(int(cfg.get("BATCH_SIZE", 5)))
        self.main_window.statusBar().showMessage("并发配置已重置", 3000)

    def _save_workdir(self):
        cfg = load_gui_config()
        cfg["default_directory"] = self.work_dir.text().strip()
        save_gui_config(cfg)
        self.check_files()
        self.main_window.statusBar().showMessage("工作目录已保存", 3000)

    def _reset_workdir(self):
        cfg = load_gui_config()
        self.work_dir.setText(str(cfg.get("default_directory", "")).strip())
        self.check_files()
        self.main_window.statusBar().showMessage("工作目录已重置", 3000)

    # -- 全量保存/加载（供 ReviewTab 启动任务时调用） --
    def load_config(self):
        cfg = load_gui_config()
        ra = cfg.get("review_api", {})
        self.review_key.setText(ra.get("api_key", ""))
        self.review_url.setText(ra.get("base_url", ""))
        self._set_api_format_combo(self.review_format, ra.get("api_format", "openai"))
        self.review_model.setText(ra.get("model", ""))
        ca = cfg.get("consistency_api", {})
        self.consist_key.setText(ca.get("api_key", ""))
        self.consist_url.setText(ca.get("base_url", ""))
        self._set_api_format_combo(self.consist_format, ca.get("api_format", "openai"))
        self.consist_model.setText(ca.get("model", ""))
        self.max_workers.setValue(int(cfg.get("MAX_WORKERS", 2)))
        self.batch_size.setValue(int(cfg.get("BATCH_SIZE", 5)))
        self.work_dir.setText(str(cfg.get("default_directory", "")).strip())

    def save_config(self):
        cfg = load_gui_config()
        cfg["review_api"] = {
            "api_key": self.review_key.text().strip(),
            "api_key_env": cfg.get("review_api", {}).get("api_key_env", ""),
            "api_format": self.review_format.currentData(),
            "base_url": self.review_url.text().strip(),
            "model": self.review_model.text().strip(),
        }
        cfg["consistency_api"] = {
            "api_key": self.consist_key.text().strip(),
            "api_key_env": cfg.get("consistency_api", {}).get("api_key_env", ""),
            "api_format": self.consist_format.currentData(),
            "base_url": self.consist_url.text().strip(),
            "model": self.consist_model.text().strip(),
        }
        cfg["MAX_WORKERS"] = self.max_workers.value()
        cfg["BATCH_SIZE"] = self.batch_size.value()
        cfg["default_directory"] = self.work_dir.text().strip()
        save_gui_config(cfg)

    def get_work_dir(self):
        return self.work_dir.text().strip()


# =========================================================================
# 页面 2: 提示词
# =========================================================================
class PromptTab(QWidget):
    def __init__(self, main_window, parent=None):
        super().__init__(parent)
        self.main_window = main_window
        self._build_ui()
        self.load_prompts()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 16)
        layout.setSpacing(16)

        # --- 作品简介 ---
        card_bg = CardFrame("作品简介")
        desc_bg = QLabel("作品背景设定，会作为上下文提供给审查模型（对应 简介.txt）")
        desc_bg.setObjectName("cardDesc")
        card_bg.add_widget(desc_bg)
        self.background_edit = QPlainTextEdit()
        self.background_edit.setPlaceholderText("在此输入作品背景设定，或从文件加载...")
        self.background_edit.setMinimumHeight(150)
        card_bg.add_widget(self.background_edit)
        bg_btns = QHBoxLayout()
        btn_load = QPushButton("\U0001F4C2 从文件加载")
        btn_load.setProperty("secondary", True)
        btn_load.setProperty("small", True)
        btn_load.clicked.connect(self._load_background)
        btn_save_file = QPushButton("\U0001F4BE 保存到文件")
        btn_save_file.setProperty("secondary", True)
        btn_save_file.setProperty("small", True)
        btn_save_file.clicked.connect(self._save_background)
        bg_btns.addWidget(btn_load)
        bg_btns.addWidget(btn_save_file)
        bg_btns.addStretch()
        btn_bg_reset = QPushButton("重置")
        btn_bg_reset.setProperty("ghost", True)
        btn_bg_reset.setProperty("small", True)
        btn_bg_reset.clicked.connect(self._reset_background)
        btn_bg_save = QPushButton("\U0001F4BE 保存")
        btn_bg_save.setProperty("small", True)
        btn_bg_save.clicked.connect(self._save_background_draft)
        bg_btns.addWidget(btn_bg_reset)
        bg_btns.addWidget(btn_bg_save)
        card_bg.add_layout(bg_btns)
        layout.addWidget(card_bg)

        # --- 批量校对 Prompt ---
        card_rp = CardFrame("批量校对 Prompt")
        self.review_policy_edit = WheelLockedPlainTextEdit()
        self.review_policy_edit.setPlaceholderText(REVIEW_POLICY_TEMPLATE)
        self.review_policy_edit.setMinimumHeight(220)
        card_rp.add_widget(self.review_policy_edit)
        card_rp.add_layout(_card_buttons(self._save_review_policy, self._reset_review_policy))
        layout.addWidget(card_rp)

        # --- 一致性 Prompt ---
        card_cp = CardFrame("一致性 Prompt")
        self.consist_policy_edit = WheelLockedPlainTextEdit()
        self.consist_policy_edit.setPlaceholderText(CONSISTENCY_POLICY_TEMPLATE)
        self.consist_policy_edit.setMinimumHeight(200)
        card_cp.add_widget(self.consist_policy_edit)
        card_cp.add_layout(_card_buttons(self._save_consist_policy, self._reset_consist_policy))
        layout.addWidget(card_cp)

        layout.addStretch()

    # -- 全量加载（初始化时调用） --
    def load_prompts(self):
        cfg = load_gui_config()
        self.review_policy_edit.setPlainText(
            normalize_policy_text("review_api", cfg.get("review_policy", ""))
        )
        self.consist_policy_edit.setPlainText(
            normalize_policy_text("consistency_api", cfg.get("consistency_policy", ""))
        )
        self._load_background_from_workdir()

    # -- 作品简介 --
    def _load_background_from_workdir(self):
        cfg = load_gui_config()
        work_dir = (
            self.main_window.settings_tab.get_work_dir()
            if hasattr(self.main_window, "settings_tab")
            else ""
        )
        draft_text = get_background_draft(cfg, work_dir)
        if draft_text:
            self.background_edit.setPlainText(draft_text)
            return
        if work_dir:
            bg_path = os.path.join(work_dir, "简介.txt")
            if os.path.exists(bg_path):
                with open(bg_path, "r", encoding="utf-8") as f:
                    self.background_edit.setPlainText(f.read())

    def _save_background_draft(self):
        work_dir = self.main_window.settings_tab.get_work_dir()
        if not work_dir:
            QMessageBox.warning(self, "提示", "请先在设置中选择工作目录")
            return
        cfg = load_gui_config()
        set_background_draft(cfg, work_dir, self.background_edit.toPlainText())
        save_gui_config(cfg)
        self.main_window.statusBar().showMessage("作品简介草稿已保存", 3000)

    def _reset_background(self):
        self._load_background_from_workdir()
        self.main_window.statusBar().showMessage("作品简介已重置", 3000)

    def _load_background(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "选择简介文件", "", "文本文件 (*.txt);;所有文件 (*)"
        )
        if path:
            with open(path, "r", encoding="utf-8") as f:
                self.background_edit.setPlainText(f.read())

    def _save_background(self):
        work_dir = self.main_window.settings_tab.get_work_dir()
        default = os.path.join(work_dir, "简介.txt") if work_dir else ""
        path, _ = QFileDialog.getSaveFileName(
            self, "保存简介文件", default, "文本文件 (*.txt)"
        )
        if path:
            with open(path, "w", encoding="utf-8") as f:
                f.write(self.background_edit.toPlainText())
            if work_dir:
                cfg = load_gui_config()
                set_background_draft(cfg, work_dir, self.background_edit.toPlainText())
                save_gui_config(cfg)
            self.main_window.statusBar().showMessage(f"简介已保存到 {path}", 3000)

    def prepare_background_for_run(self, work_dir):
        return write_runtime_background(work_dir, self.background_edit.toPlainText())

    # -- 审查策略 --
    def _save_review_policy(self):
        cfg = load_gui_config()
        cfg["review_policy"] = self.review_policy_edit.toPlainText().strip()
        save_gui_config(cfg)
        self.main_window.statusBar().showMessage("审查策略已保存", 3000)

    def _reset_review_policy(self):
        cfg = load_gui_config()
        self.review_policy_edit.setPlainText(
            normalize_policy_text("review_api", cfg.get("review_policy", ""))
        )
        self.main_window.statusBar().showMessage("审查策略已重置", 3000)

    # -- 一致性策略 --
    def _save_consist_policy(self):
        cfg = load_gui_config()
        cfg["consistency_policy"] = self.consist_policy_edit.toPlainText().strip()
        save_gui_config(cfg)
        self.main_window.statusBar().showMessage("一致性策略已保存", 3000)

    def _reset_consist_policy(self):
        cfg = load_gui_config()
        self.consist_policy_edit.setPlainText(
            normalize_policy_text("consistency_api", cfg.get("consistency_policy", ""))
        )
        self.main_window.statusBar().showMessage("一致性策略已重置", 3000)


# =========================================================================
# 页面 3: 校对（核心操作页）
# =========================================================================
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


class ReviewTab(QWidget):
    def __init__(self, main_window, parent=None):
        super().__init__(parent)
        self.main_window = main_window
        self._worker = None
        self._fixes_items = []
        self._start_time = 0.0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._update_elapsed)
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 16)
        layout.setSpacing(16)

        # ===== 步骤流水线 =====
        card_step = CardFrame("执行流程")
        desc = QLabel("点击步骤圆圈可选择/取消该阶段")
        desc.setObjectName("cardDesc")
        card_step.add_widget(desc)
        self.stepper = StepperWidget()
        card_step.add_widget(self.stepper)
        layout.addWidget(card_step)

        # ===== 操作区 =====
        card_ctrl = CardFrame("操作")
        btn_row = QHBoxLayout()
        self.btn_start = QPushButton("\u25B6 开始校对")
        self.btn_start.clicked.connect(self._start_review)
        self.btn_stop = QPushButton("\u25A0 停止")
        self.btn_stop.setProperty("stop", True)
        self.btn_stop.setEnabled(False)
        self.btn_stop.clicked.connect(self._stop_review)
        self.btn_continue = QPushButton("\u21BB 继续上次任务")
        self.btn_continue.setProperty("secondary", True)
        self.btn_continue.clicked.connect(self._continue_review)
        btn_row.addWidget(self.btn_start)
        btn_row.addWidget(self.btn_stop)
        btn_row.addSpacing(12)
        btn_row.addWidget(self.btn_continue)
        btn_row.addStretch()
        card_ctrl.add_layout(btn_row)
        layout.addWidget(card_ctrl)

        # ===== 进度 =====
        card_p = CardFrame("进度")
        self.lbl_action = QLabel("等待开始")
        self.lbl_action.setStyleSheet("color: #6B7280; font-size: 13px;")
        card_p.add_widget(self.lbl_action)
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        card_p.add_widget(self.progress_bar)
        self.lbl_elapsed = QLabel("已用时: 00:00")
        card_p.add_widget(self.lbl_elapsed)
        layout.addWidget(card_p)

        # ===== 结果摘要 =====
        card_res = CardFrame("结果摘要")
        self.lbl_result = QLabel("尚未运行")
        card_res.add_widget(self.lbl_result)
        res_btns = QHBoxLayout()
        btn_open = QPushButton("\U0001F4C1 打开输出目录")
        btn_open.setProperty("secondary", True)
        btn_open.clicked.connect(self._open_output_dir)
        self.btn_retry = QPushButton("\u21BB 重试失败条目")
        self.btn_retry.setProperty("secondary", True)
        self.btn_retry.setVisible(False)
        self.btn_retry.clicked.connect(self._retry_failed)
        self.btn_show_fixes = QPushButton("\U0001F4CB 查看修正明细")
        self.btn_show_fixes.setProperty("secondary", True)
        self.btn_show_fixes.setEnabled(False)
        self.btn_show_fixes.clicked.connect(self._show_fixes_dialog)
        res_btns.addWidget(btn_open)
        res_btns.addWidget(self.btn_retry)
        res_btns.addWidget(self.btn_show_fixes)
        res_btns.addStretch()
        card_res.add_layout(res_btns)
        layout.addWidget(card_res)

        layout.addStretch()

    # -- 启动 --
    def _start_review(self):
        work_dir = self.main_window.settings_tab.get_work_dir()
        if not work_dir or not os.path.isdir(work_dir):
            QMessageBox.warning(self, "提示", "请先在设置中选择有效的工作目录")
            return

        self.main_window.settings_tab.save_config()
        stages = self.stepper.get_selected_stages()
        if not stages:
            QMessageBox.warning(self, "提示", "请至少选择一个执行阶段（点击步骤圆圈）")
            return

        from gui_worker import has_resumable_task, validate_stage_options

        validation_message = validate_stage_options(stages)
        if validation_message:
            QMessageBox.warning(self, "提示", validation_message)
            return

        if has_resumable_task(work_dir):
            reply = QMessageBox.question(
                self,
                "确认开始新任务",
                "检测到可继续任务。开始新任务会从头执行并覆盖本轮临时结果，是否继续？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return

        background_path = self.main_window.prompt_tab.prepare_background_for_run(work_dir)
        options = {
            "mode": "new",
            "stages": stages,
            "retry_only": False,
            "limit": None,
            "detail": "output_detail.txt",
            "background": background_path,
            "original": "output.xlsx",
        }
        self.stepper.reset(keep_selection=True)
        self._start_worker(work_dir, options, "=== 新任务启动 ===")

    def _continue_review(self):
        work_dir = self.main_window.settings_tab.get_work_dir()
        if not work_dir or not os.path.isdir(work_dir):
            QMessageBox.warning(self, "提示", "请先在设置中选择有效的工作目录")
            return

        self.main_window.settings_tab.save_config()
        from gui_worker import has_resumable_task

        if not has_resumable_task(work_dir):
            QMessageBox.information(self, "提示", "当前没有可继续的任务")
            self._refresh_continue_button()
            return
        background_path = self.main_window.prompt_tab.prepare_background_for_run(work_dir)
        self._start_worker(
            work_dir,
            {"mode": "continue", "background_override": background_path},
            "=== 继续上次任务 ===",
        )

    def _retry_failed(self):
        work_dir = self.main_window.settings_tab.get_work_dir()
        if not work_dir or not os.path.isdir(work_dir):
            return
        self.main_window.settings_tab.save_config()
        background_path = self.main_window.prompt_tab.prepare_background_for_run(work_dir)
        options = {
            "mode": "new",
            "stages": [1],
            "retry_only": True,
            "limit": None,
            "detail": "output_detail.txt",
            "background": background_path,
            "original": "output.xlsx",
        }
        self.btn_retry.setVisible(False)
        self.stepper.set_selected_stages([1])
        self.stepper.reset(keep_selection=True)
        self._start_worker(work_dir, options, "=== 重试失败条目 ===")

    def _start_worker(self, work_dir, options, start_log):
        from gui_worker import PipelineWorker

        self._worker = PipelineWorker(
            self.main_window.get_config_path(), work_dir, options
        )
        self._worker.progress_updated.connect(self._on_progress)
        self._worker.log_message.connect(self.main_window.log_tab.append_log)
        self._worker.stage_changed.connect(self._on_stage_changed)
        self._worker.task_finished.connect(self._on_finished)
        self._worker.task_error.connect(self._on_error)
        self._worker.finished.connect(self._on_worker_stopped)

        self.btn_start.setEnabled(False)
        self.btn_continue.setEnabled(False)
        self.btn_stop.setEnabled(True)
        self.btn_retry.setVisible(False)
        self._fixes_items = []
        self.btn_show_fixes.setEnabled(False)
        self.stepper.set_interactive(False)
        self.progress_bar.setValue(0)
        self.lbl_action.setText("正在启动...")
        self.lbl_result.setText("运行中...")
        self.main_window.statusBar().showMessage("校对进行中...")
        self.main_window.log_tab.append_log("INFO", start_log)

        self._start_time = time.monotonic()
        self._timer.start(1000)
        self._worker.start()

    def _stop_review(self):
        if self._worker:
            self._worker.request_stop()
            self.btn_stop.setEnabled(False)
            self.main_window.log_tab.append_log("WARN", "正在停止任务...")

    # -- 回调 --
    def _on_progress(self, current, total, message):
        if total > 0:
            safe_current = max(0, min(int(current), int(total)))
            pct = int(safe_current / total * 100)
            self.progress_bar.setValue(pct)
            self.progress_bar.setFormat(f"{message}  {pct}%")
            self.lbl_action.setText(f"正在处理: {message}")

    def _on_stage_changed(self, stage_idx, stage_name):
        if stage_idx == 1:
            self.stepper.set_stage_status(1, "active")
        elif stage_idx == 2:
            if self.stepper.get_stage_status(1) == "active":
                self.stepper.set_stage_status(1, "completed")
            self.stepper.set_stage_status(2, "active")

        self.lbl_action.setText(f"当前: {stage_name}")
        self.progress_bar.setValue(0)
        self.main_window.log_tab.append_log("INFO", f"--- {stage_name} ---")

    def _on_finished(self, summary):
        self._timer.stop()
        self.btn_stop.setEnabled(False)

        elapsed = summary.get("elapsed_seconds", 0)
        m, s = int(elapsed) // 60, int(elapsed) % 60

        if summary.get("cancelled"):
            self.lbl_action.setText("已取消")
            self.lbl_result.setText(f"任务已取消 (已用时 {m}m {s}s)")
            self.main_window.statusBar().showMessage("任务已取消")
        else:
            if self.stepper.get_stage_status(1) == "active":
                self.stepper.set_stage_status(1, "completed")
            if self.stepper.get_stage_status(2) == "active":
                self.stepper.set_stage_status(2, "completed")
            self.progress_bar.setValue(100)
            self.lbl_action.setText("已完成")
            parts = [f"已完成 (用时 {m}m {s}s)"]
            if "issues_count" in summary:
                parts.append(f"修正: {summary.get('fixes_count', 0)} 条")
            if "final_output" in summary:
                parts.append(f"输出: {summary['final_output']}")
            self.lbl_result.setText("  |  ".join(parts))
            self.main_window.statusBar().showMessage("校对完成!")

        self._fixes_items = list(summary.get("fixes_items", []))
        self.btn_show_fixes.setEnabled(bool(self._fixes_items))

        work_dir = self.main_window.settings_tab.get_work_dir()
        failed_path = os.path.join(work_dir, "_failed_entries.json") if work_dir else ""
        self.btn_retry.setVisible(bool(failed_path and os.path.exists(failed_path)))

        self.main_window.log_tab.append_log("INFO", f"=== 任务结束 ({m}m {s}s) ===")

    def _on_error(self, message):
        self._timer.stop()
        self.btn_stop.setEnabled(False)
        self.lbl_action.setText("出错")
        self.lbl_result.setText(f"错误: {message[:100]}")
        self._fixes_items = []
        self.btn_show_fixes.setEnabled(False)
        self.main_window.statusBar().showMessage("任务出错")
        self.main_window.log_tab.append_log("ERROR", message)

        work_dir = self.main_window.settings_tab.get_work_dir()
        failed_path = os.path.join(work_dir, "_failed_entries.json") if work_dir else ""
        self.btn_retry.setVisible(bool(failed_path and os.path.exists(failed_path)))

        QMessageBox.critical(self, "任务错误", message)

    def _on_worker_stopped(self):
        if self._worker:
            self._worker.deleteLater()
        self._worker = None
        self.btn_start.setEnabled(True)
        self.btn_stop.setEnabled(False)
        self.stepper.set_interactive(True)
        self._refresh_continue_button()

    def _refresh_continue_button(self):
        work_dir = self.main_window.settings_tab.get_work_dir()
        if self._worker and self._worker.isRunning():
            self.btn_continue.setEnabled(False)
            return
        from gui_worker import has_resumable_task

        self.btn_continue.setEnabled(has_resumable_task(work_dir))

    def _update_elapsed(self):
        elapsed = time.monotonic() - self._start_time
        m, s = int(elapsed) // 60, int(elapsed) % 60
        self.lbl_elapsed.setText(f"已用时: {m:02d}:{s:02d}")

    def _open_output_dir(self):
        work_dir = self.main_window.settings_tab.get_work_dir()
        if work_dir and os.path.isdir(work_dir):
            os.startfile(work_dir)

    def _show_fixes_dialog(self):
        if not self._fixes_items:
            QMessageBox.information(self, "提示", "当前没有可展示的修正明细")
            return
        dialog = FixesDetailDialog(self._fixes_items, self)
        dialog.exec()


# =========================================================================
# 页面 4: 日志
# =========================================================================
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
