# -*- coding: utf-8 -*-
"""GUI 输入组件。"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QPlainTextEdit


WHEEL_SCROLL_STEP_MULTIPLIER = 3


class WheelLockedPlainTextEdit(QPlainTextEdit):
    """优先在输入框内部滚动，避免滚轮带动外层页面。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)

    def wheelEvent(self, event):
        scrollbar = self.verticalScrollBar()
        if scrollbar.maximum() <= scrollbar.minimum():
            super().wheelEvent(event)
            return

        pixel_delta = event.pixelDelta().y()
        if pixel_delta:
            scrollbar.setValue(scrollbar.value() - pixel_delta)
            event.accept()
            return

        angle_delta = event.angleDelta().y()
        if angle_delta:
            steps = angle_delta / 120
            distance = round(scrollbar.singleStep() * WHEEL_SCROLL_STEP_MULTIPLIER * steps)
            if distance:
                scrollbar.setValue(scrollbar.value() - distance)
                event.accept()
                return

        super().wheelEvent(event)
        event.accept()
