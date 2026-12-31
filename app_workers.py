# 🚀 アンインストール実行スレッド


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


class UninstallWorker(QThread):
    finished_with = Signal(int, str)

    def __init__(self, command: str, demo: bool = False):
        super().__init__()
        self.command = command
        self.demo = demo

    def run(self) -> None:
        if self.demo:
            time.sleep(1.2)
            self.finished_with.emit(0, "")
            return
        try:
            process = subprocess.Popen(self.command, shell=False)
            code = process.wait()
            # 💡 子プロセスで続行するアンインストーラー向けに少し待つ
            time.sleep(1.5)
            self.finished_with.emit(code, "")
        except Exception as exc:  # 起動失敗など
            self.finished_with.emit(-1, str(exc))


class StoreLoadWorker(QThread):
    """Get-AppxPackage は数秒かかるため別スレッドで読む。"""

    finished_with = Signal(list, str)

    def __init__(self, include_system: bool):
        super().__init__()
        self.include_system = include_system

    def run(self) -> None:
        try:
            apps = core.load_store_apps(include_system=self.include_system)
            self.finished_with.emit(apps, "")
        except Exception as exc:
            self.finished_with.emit([], str(exc))


# 🧪 アンインストール確認ダイアログ


class RestorePointWorker(QThread):
    """復元ポイント作成は数十秒かかることがあるため別スレッドで実行する。"""

    finished_with = Signal(bool, str)

    def __init__(self, app_name: str, demo: bool = False):
        super().__init__()
        self.app_name = app_name
        self.demo = demo

    def run(self) -> None:
        if self.demo:
            time.sleep(0.8)
            self.finished_with.emit(
                True,
                "復元ポイントを作成しました: "
                + core.restore_point_description(self.app_name),
            )
            return
        ok, message = core.create_restore_point(self.app_name)
        self.finished_with.emit(ok, message)


class BatchUninstallWorker(QThread):
    """複数アプリを1件ずつ順番にアンインストールする。"""

    progress_changed = Signal(int, int, str)
    finished_with = Signal(list, bool)

    def __init__(
        self,
        plan: list[tuple[InstalledApp, list[str]]],
        demo: bool = False,
    ):
        super().__init__()
        self.plan = plan
        self.demo = demo
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True

    def run(self) -> None:
        results: list[tuple[InstalledApp, int, str]] = []
        for index, (app, command) in enumerate(self.plan, start=1):
            if self._cancelled:
                break
            self.progress_changed.emit(index, len(self.plan), app.name)
            if self.demo:
                time.sleep(0.7)
                results.append((app, 0, ""))
                continue
            try:
                process = subprocess.Popen(command, shell=False)
                code = process.wait()
                time.sleep(1.0)
                results.append((app, code, ""))
            except Exception as exc:
                results.append((app, -1, str(exc)))
        self.finished_with.emit(results, self._cancelled)
