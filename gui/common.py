# -*- coding: utf-8 -*-
"""Shared GUI widgets and layout helpers."""

from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)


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
