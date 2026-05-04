# -*- coding: utf-8 -*-
"""Two-stage review stepper widget."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QLabel, QWidget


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
