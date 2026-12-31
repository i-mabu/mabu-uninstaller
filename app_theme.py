# 🎨 テーマ（ライト既定、ダーク切替可）


from __future__ import annotations

import os
import subprocess
import sys
import time
from datetime import date, timedelta
from urllib.parse import quote_plus

from PySide6.QtCore import QEvent, QSettings, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import (
    QAction,
    QIcon,
    QActionGroup,
    QBrush,
    QColor,
    QDesktopServices,
    QFont,
    QKeySequence,
    QShortcut,
)
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QFileDialog,
    QFileIconProvider,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressDialog,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

import core
from core import InstalledApp, LeftoverItem


# 📌 テーマ（ライト既定、ダーク切替可）

DARK_STYLE = """
QMainWindow, QDialog { background: #171a21; color: #e6e9f0; }
QWidget { font-family: "Yu Gothic UI", "Segoe UI", sans-serif; font-size: 13px; }
QLabel#title { font-size: 20px; font-weight: 700; color: #ffffff; }
QLabel#subtitle { color: #9aa4b5; font-size: 12px; }
QLabel#detailName { font-size: 16px; font-weight: 700; color: #ffffff; }
QLabel#muted { color: #9aa4b5; }
QLabel#mono { color: #7f8a9c; font-family: Consolas, monospace; font-size: 11px; }
QLineEdit {
    background: #222836; border: 1px solid #343c4f; border-radius: 8px;
    padding: 7px 12px; color: #e6e9f0; selection-background-color: #2f6f8f;
}
QLineEdit:focus { border-color: #4cc2ff; }
QPushButton {
    background: #262d3d; border: 1px solid #39435a; border-radius: 8px;
    padding: 7px 14px; color: #e6e9f0;
}
QPushButton:hover { background: #303a50; }
QPushButton:disabled { color: #5c6577; background: #1d222e; }
QPushButton#primary {
    background: #b23a48; border-color: #cf4a5a; color: #ffffff; font-weight: 700;
}
QPushButton#primary:hover { background: #c44555; }
QPushButton#accent {
    background: #14532d; border-color: #1f7a44; color: #d9fbe7;
}
QPushButton#accent:hover { background: #1a6b3a; }
QTableWidget {
    background: #1c212d; alternate-background-color: #202634; color: #e6e9f0;
    border: 1px solid #2c3447; border-radius: 10px; gridline-color: #262e40;
    selection-background-color: #274b63; selection-color: #ffffff;
}
QTableWidget::item { padding: 4px 6px; border: none; }
QTableWidget::item:selected { background: #274b63; color: #ffffff; }
QHeaderView::section {
    background: #222836; color: #aeb8c9; border: none;
    border-bottom: 1px solid #343c4f; padding: 7px 6px; font-weight: 700;
}
QCheckBox { spacing: 6px; color: #c4ccd9; }
QCheckBox::indicator {
    width: 16px; height: 16px; border-radius: 4px;
    border: 1px solid #46536e; background: #222836;
}
QCheckBox::indicator:checked { background: #4cc2ff; border-color: #4cc2ff; }
QStatusBar { background: #14171e; color: #9aa4b5; }
QMenuBar { background: #14171e; color: #e6e9f0; }
QMenuBar::item:selected { background: #262d3d; }
QMenu { background: #222836; color: #e6e9f0; border: 1px solid #39435a; }
QMenu::item:selected { background: #274b63; }
QFrame#detail {
    background: #1c212d; border: 1px solid #2c3447; border-radius: 10px;
}
QScrollBar:vertical { background: #1c212d; width: 12px; }
QScrollBar::handle:vertical { background: #39435a; border-radius: 6px; }
QWidget#bottomBar { background: #14171e; }
QLabel#status { color: #9aa4b5; }
"""

LIGHT_STYLE = """
QMainWindow, QDialog { background: #f0f0f0; color: #1a1a1a; }
QWidget { font-family: "Yu Gothic UI", "Segoe UI", sans-serif; font-size: 13px; }
QLabel#detailName { font-size: 15px; font-weight: 700; color: #1a1a1a; }
QLabel#muted { color: #5a5a5a; }
QLabel#mono { color: #5a5a5a; font-family: Consolas, monospace; font-size: 11px; }
QLabel#status { color: #333333; }
QLineEdit {
    background: #ffffff; border: 1px solid #c8c8c8; border-radius: 2px;
    padding: 4px 8px; color: #1a1a1a; selection-background-color: #b5d7f5;
}
QLineEdit:focus { border-color: #0078d7; }
QPushButton {
    background: #f5f5f5; border: 1px solid #c8c8c8; border-radius: 2px;
    padding: 5px 16px; color: #1a1a1a;
}
QPushButton:hover { background: #e5f1fb; border-color: #0078d7; }
QPushButton:disabled { color: #a0a0a0; background: #f0f0f0; }
QPushButton#primary { font-weight: 700; }
QTableWidget {
    background: #ffffff; alternate-background-color: #ffffff; color: #1a1a1a;
    border: none; gridline-color: #e8e8e8;
    selection-background-color: #cce8ff; selection-color: #000000;
}
QTableWidget::item { padding: 2px 6px; border: none; }
QTableWidget::item:selected { background: #cce8ff; color: #000000; }
QHeaderView::section {
    background: #f5f6f7; color: #333333; border: none;
    border-right: 1px solid #e0e0e0; border-bottom: 1px solid #d8d8d8;
    padding: 5px 6px; font-weight: 400; text-align: left;
}
QCheckBox { spacing: 6px; color: #1a1a1a; }
QMenuBar { background: #f0f0f0; color: #1a1a1a; }
QMenuBar::item { padding: 4px 10px; background: transparent; }
QMenuBar::item:selected { background: #cce8ff; }
QMenu { background: #ffffff; color: #1a1a1a; border: 1px solid #c8c8c8; }
QMenu::item { padding: 5px 28px 5px 24px; }
QMenu::item:selected { background: #cce8ff; }
QMenu::item:disabled { color: #a0a0a0; }
QWidget#bottomBar { background: #f0f0f0; border-top: 1px solid #d8d8d8; }
QScrollBar:vertical { background: #f0f0f0; width: 14px; }
QScrollBar::handle:vertical { background: #c8c8c8; border-radius: 0; }
"""

STYLE = LIGHT_STYLE
