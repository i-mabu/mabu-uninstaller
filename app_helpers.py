# 📌 画面の補助（並び替え・管理者判定・アイコン）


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


# 📌 補助


class SortableItem(QTableWidgetItem):
    """数値・日付でも正しく並ぶテーブルセル。"""

    def __init__(self, text: str, sort_value=None):
        super().__init__(text)
        self.sort_value = text.lower() if sort_value is None else sort_value

    def __lt__(self, other):
        if isinstance(other, SortableItem):
            return self.sort_value < other.sort_value
        return super().__lt__(other)


def is_admin() -> bool:
    if sys.platform != "win32":
        return False
    try:
        import ctypes

        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def restart_as_admin() -> bool:
    if sys.platform != "win32":
        return False
    import ctypes

    if getattr(sys, "frozen", False):
        executable = sys.executable
        params = " ".join(f'"{a}"' for a in sys.argv[1:])
    else:
        executable = sys.executable
        script = os.path.abspath(sys.argv[0])
        params = " ".join([f'"{script}"'] + [f'"{a}"' for a in sys.argv[1:]])
    result = ctypes.windll.shell32.ShellExecuteW(
        None, "runas", executable, params, None, 1
    )
    return result > 32


# 🚀 アンインストール実行スレッド


def app_icon_path() -> str:
    """自作アイコンのパス（exe化時は同梱先から探す）。"""
    candidates = []
    meipass = getattr(sys, "_MEIPASS", "")
    if meipass:
        candidates.append(
            os.path.join(meipass, "assets", "mabu-uninstaller.ico")
        )
        candidates.append(
            os.path.join(meipass, "assets", "mabu-uninstaller.png")
        )
    here = os.path.dirname(os.path.abspath(__file__))
    candidates.append(os.path.join(here, "assets", "mabu-uninstaller.ico"))
    candidates.append(os.path.join(here, "assets", "mabu-uninstaller.png"))
    for candidate in candidates:
        if os.path.exists(candidate):
            return candidate
    return ""


def load_app_icon() -> QIcon:
    path = app_icon_path()
    return QIcon(path) if path else QIcon()
