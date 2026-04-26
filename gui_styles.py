# -*- coding: utf-8 -*-
"""QSS 样式表 — 浅色主题 + 卡片风格（v3 视觉精修）。"""

# 日志颜色（标签着色：INFO蓝紫、WARN橙、ERROR红）
LOG_COLORS = {
    "INFO": "#6366F1",
    "WARN": "#D97706",
    "ERROR": "#DC2626",
}

# 调色板常量（蓝紫/靛蓝主题）
COLORS = {
    "bg": "#F0F2F5",
    "sidebar_bg": "#FFFFFF",
    "sidebar_border": "#E5E7EB",
    "sidebar_hover": "#F5F3FF",
    "sidebar_selected": "#EEF2FF",
    "sidebar_accent": "#6366F1",
    "card_bg": "#FFFFFF",
    "card_border": "#E5E7EB",
    "text_primary": "#334155",
    "text_secondary": "#6B7280",
    "text_muted": "#9CA3AF",
    "hint_text": "#8c98a4",
    "input_bg": "#FFFFFF",
    "input_border": "#D1D5DB",
    "input_focus": "#6366F1",
    "primary": "#6366F1",
    "primary_hover": "#4F46E5",
    "secondary_bg": "#F3F4F6",
    "secondary_hover": "#E5E7EB",
    "secondary_text": "#374151",
    "progress_bg": "#E5E7EB",
    "progress_chunk": "#6366F1",
    "success": "#10B981",
    "warning": "#F59E0B",
    "error": "#EF4444",
}

# 现代系统字体栈
FONT_FAMILY = '"Segoe UI", "Microsoft YaHei", Arial, sans-serif'

MAIN_STYLE = f"""
/* ===== 全局 ===== */
QMainWindow, QWidget#centralWidget {{
    background: #F0F2F5;
    font-family: {FONT_FAMILY};
    font-size: 14px;
    color: #334155;
}}

/* ===== 侧边栏 ===== */
QWidget#sidebar {{
    background: #FFFFFF;
    border-right: 1px solid #E5E7EB;
}}

QLabel#brandName {{
    font-size: 15px;
    font-weight: 800;
    color: #6366F1;
    padding: 0 0 16px 0;
    letter-spacing: 1px;
}}

QLabel#appVersion {{
    font-size: 11px;
    color: #9CA3AF;
    padding: 8px 16px 12px 16px;
}}

QListWidget#navList {{
    background: transparent;
    border: none;
    outline: none;
    font-size: 14px;
    padding: 4px 8px;
}}

QListWidget#navList::item {{
    padding: 10px 16px;
    border-radius: 6px;
    margin: 2px 0;
    color: #9CA3AF;
}}

QListWidget#navList::item:hover {{
    background: #F5F3FF;
    color: #374151;
}}

QListWidget#navList::item:selected {{
    background: #EEF2FF;
    color: #4F46E5;
    font-weight: bold;
    border-left: 3px solid #6366F1;
}}

/* ===== Header 横幅 ===== */
QFrame#headerBanner {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #EEF2FF, stop:0.5 #F5F3FF, stop:1 #EDE9FE);
    border: 1px solid #E0E7FF;
    border-radius: 12px;
}}

QLabel#headerBadge {{
    font-size: 11px;
    font-weight: 700;
    color: #6366F1;
    letter-spacing: 1px;
    padding: 4px 12px;
    background: #FFFFFF;
    border: 1px solid #C7D2FE;
    border-radius: 12px;
}}

QLabel#headerTitle {{
    font-size: 24px;
    font-weight: 800;
    color: #1E293B;
    padding: 0;
    background: transparent;
}}

QLabel#headerSubtitle {{
    font-size: 13px;
    color: #64748B;
    padding: 0;
    background: transparent;
}}

/* ===== 滚动区域 ===== */
QScrollArea {{
    background: transparent;
    border: none;
}}

QScrollArea > QWidget > QWidget {{
    background: transparent;
}}

QScrollBar:vertical {{
    background: #F0F2F5;
    width: 10px;
    border: none;
}}

QScrollBar::handle:vertical {{
    background: #D1D5DB;
    border-radius: 4px;
    min-height: 30px;
}}

QScrollBar::handle:vertical:hover {{
    background: #9CA3AF;
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0;
}}

/* ===== 卡片 ===== */
QFrame#card {{
    background: #FFFFFF;
    border: 1px solid #E5E7EB;
    border-radius: 10px;
}}

QLabel#cardTitle {{
    font-size: 17px;
    font-weight: 700;
    color: #1E293B;
}}

QLabel#cardDesc {{
    font-size: 12px;
    color: #8c98a4;
}}

QLabel#sectionTitle {{
    font-size: 14px;
    font-weight: 600;
    color: #374151;
    padding-top: 2px;
}}

/* ===== 分隔线 ===== */
QFrame#separator {{
    background: #E5E7EB;
    max-height: 1px;
    min-height: 1px;
    margin: 4px 0;
}}

/* ===== 输入控件 ===== */
QLineEdit, QSpinBox, QComboBox {{
    background: #FFFFFF;
    border: 1.5px solid #D1D5DB;
    border-radius: 8px;
    padding: 8px 12px;
    color: #334155;
    font-size: 14px;
    min-height: 20px;
}}

QLineEdit:focus, QSpinBox:focus, QComboBox:focus {{
    border: 2px solid #6366F1;
}}

QComboBox::drop-down {{
    border: none;
    padding-right: 8px;
}}

QComboBox::down-arrow {{
    width: 12px;
    height: 12px;
}}

QSpinBox::up-button, QSpinBox::down-button {{
    border: none;
    width: 18px;
}}

QPlainTextEdit {{
    background: #FFFFFF;
    border: 1.5px solid #D1D5DB;
    border-radius: 8px;
    color: #334155;
    font-family: {FONT_FAMILY};
    font-size: 14px;
    padding: 8px 10px;
}}

QPlainTextEdit:focus {{
    border: 2px solid #6366F1;
}}

QPlainTextEdit QScrollBar:vertical {{
    width: 14px;
    margin: 2px 2px 2px 0;
}}

QPlainTextEdit QScrollBar::handle:vertical {{
    border-radius: 6px;
    min-height: 40px;
}}

QTextBrowser {{
    background: #FAFAFA;
    border: 1px solid #E5E7EB;
    border-radius: 8px;
    color: #374151;
    font-family: "Consolas", "Fira Code", "Microsoft YaHei", monospace;
    font-size: 13px;
    padding: 10px;
}}

/* ===== 按钮 — 主按钮 (Primary) ===== */
QPushButton {{
    background: #6366F1;
    color: #FFFFFF;
    border: none;
    border-radius: 8px;
    padding: 8px 20px;
    font-size: 14px;
    font-weight: 600;
    min-height: 18px;
}}

QPushButton:hover {{
    background: #4F46E5;
}}

QPushButton:pressed {{
    background: #3730A3;
}}

QPushButton:disabled {{
    background: #E5E7EB;
    color: #9CA3AF;
}}

/* ===== 按钮 — 次级按钮 (Secondary) ===== */
QPushButton[secondary="true"] {{
    background: #FFFFFF;
    color: #374151;
    border: 1px solid #D1D5DB;
    font-weight: normal;
}}

QPushButton[secondary="true"]:hover {{
    background: #F3F4F6;
    border-color: #C0C5CC;
}}

QPushButton[secondary="true"]:pressed {{
    background: #E5E7EB;
}}

QPushButton[secondary="true"]:disabled {{
    background: #F9FAFB;
    color: #C0C5CC;
    border-color: #E5E7EB;
}}

/* ===== 按钮 — 幽灵按钮 (Ghost) ===== */
QPushButton[ghost="true"] {{
    background: transparent;
    color: #6B7280;
    border: none;
    font-weight: normal;
}}

QPushButton[ghost="true"]:hover {{
    background: #F3F4F6;
    color: #374151;
}}

QPushButton[ghost="true"]:pressed {{
    background: #E5E7EB;
}}

QPushButton[ghost="true"]:disabled {{
    color: #D1D5DB;
    background: transparent;
}}

/* ===== 按钮 — 停止按钮 ===== */
QPushButton[stop="true"] {{
    background: #FFFFFF;
    color: #6B7280;
    border: 1px solid #D1D5DB;
    font-weight: normal;
}}

QPushButton[stop="true"]:hover {{
    background: #FEE2E2;
    color: #DC2626;
    border-color: #FECACA;
}}

/* ===== 按钮 — 危险按钮 ===== */
QPushButton[danger="true"] {{
    background: #EF4444;
    color: #FFFFFF;
}}

QPushButton[danger="true"]:hover {{
    background: #DC2626;
}}

/* ===== 按钮 — 小号 ===== */
QPushButton[small="true"] {{
    padding: 5px 14px;
    font-size: 13px;
    font-weight: normal;
    min-height: 14px;
    border-radius: 6px;
}}

/* ===== 进度条 ===== */
QProgressBar {{
    background: #E5E7EB;
    border: none;
    border-radius: 6px;
    text-align: center;
    color: #374151;
    font-size: 13px;
    min-height: 22px;
}}

QProgressBar::chunk {{
    background: #6366F1;
    border-radius: 6px;
}}

/* ===== 复选框 ===== */
QCheckBox {{
    color: #374151;
    spacing: 8px;
    font-size: 14px;
}}

QCheckBox::indicator {{
    width: 18px;
    height: 18px;
    border-radius: 4px;
    border: 2px solid #D1D5DB;
    background: #FFFFFF;
}}

QCheckBox::indicator:checked {{
    background: #6366F1;
    border-color: #6366F1;
}}

/* ===== 标签 ===== */
QLabel {{
    color: #374151;
    font-size: 14px;
}}

QLabel#fieldLabel {{
    color: #6B7280;
    font-size: 13px;
}}

QLabel#statusGood {{
    color: #10B981;
    font-weight: bold;
}}

QLabel#statusBad {{
    color: #EF4444;
    font-weight: bold;
}}

/* ===== 状态栏 ===== */
QStatusBar {{
    background: #FFFFFF;
    color: #6B7280;
    border-top: 1px solid #E5E7EB;
    font-size: 13px;
    min-height: 28px;
    padding: 0 16px;
}}

/* ===== 对话框 ===== */
QDialog {{
    background: #F8FAFC;
    font-family: {FONT_FAMILY};
    color: #334155;
}}

/* ===== QTableWidget（修正明细弹窗） ===== */
QTableWidget {{
    background: #FFFFFF;
    border: 1px solid #E5E7EB;
    border-radius: 8px;
    gridline-color: transparent;
    font-size: 14px;
    color: #334155;
}}

QTableWidget::item {{
    padding: 10px 16px;
    border-bottom: 1px solid #F1F5F9;
}}

QTableWidget::item:selected {{
    background: #EFF6FF;
    color: #1E293B;
}}

QTableWidget::item:alternate {{
    background: #FAFAFA;
}}

QHeaderView::section {{
    background: #F8FAFC;
    color: #64748B;
    font-size: 13px;
    font-weight: 600;
    padding: 10px 16px;
    border: none;
    border-bottom: 2px solid #E2E8F0;
}}
"""
