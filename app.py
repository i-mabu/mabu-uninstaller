# 🎨 Mabu Uninstaller の画面（PySide6）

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


class BatchConfirmDialog(QDialog):
    """一括アンインストール／一括強制削除の確認画面。"""

    def __init__(
        self,
        apps: list[InstalledApp],
        parent=None,
        restore_default: bool = True,
        mode: str = "uninstall",  # uninstall / force
    ):
        super().__init__(parent)
        self.mode = mode
        self.setWindowTitle(
            "一括強制削除の確認"
            if mode == "force"
            else "一括アンインストールの確認"
        )
        self.setMinimumWidth(520)
        layout = QVBoxLayout(self)

        total = sum(app.size_bytes for app in apps)
        if mode == "force":
            title_text = (
                f"{len(apps)} 件のアプリの残骸をまとめて探します"
                f"（合計 {core.format_size(total)}）"
            )
        else:
            title_text = (
                f"{len(apps)} 件のアプリを順番にアンインストールします"
                f"（合計 {core.format_size(total)}）"
            )
        title = QLabel(title_text)
        title.setObjectName("detailName")
        title.setWordWrap(True)
        layout.addWidget(title)

        table = QTableWidget(len(apps), 2)
        table.setHorizontalHeaderLabels(["プログラム名", "サイズ"])
        table.verticalHeader().setVisible(False)
        table.setEditTriggers(QTableWidget.NoEditTriggers)
        table.setSelectionMode(QTableWidget.NoSelection)
        table.setShowGrid(False)
        for row, app in enumerate(apps):
            name_item = QTableWidgetItem(app.name)
            if mode == "uninstall" and (
                app.no_remove or not app.uninstall_string
            ):
                name_item.setText(f"{app.name}（削除不可のため除外）")
                name_item.setForeground(QColor("#9e9e9e"))
            table.setItem(row, 0, name_item)
            table.setItem(
                row, 1, QTableWidgetItem(core.format_size(app.size_bytes))
            )
        table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.Stretch
        )
        table.setColumnWidth(1, 110)
        table.setMaximumHeight(240)
        layout.addWidget(table)

        self.quiet_check = QCheckBox(
            "可能なものはサイレントで実行する（画面を出さない）"
        )
        self.scan_check = QCheckBox(
            "終了後に残骸をまとめて探す"
        )
        self.scan_check.setChecked(True)
        if mode == "uninstall":
            layout.addWidget(self.quiet_check)
            layout.addWidget(self.scan_check)

        self.restore_check = QCheckBox(
            "削除前に復元ポイントを作成する（1回だけ・要管理者権限）"
        )
        self.restore_check.setChecked(restore_default)
        layout.addWidget(self.restore_check)

        if mode == "force":
            note_text = (
                "全アプリ分のサービスとプロセスをまとめて確認して止めてから、"
                "残骸候補を1つの画面にまとめて表示します。"
                "アプリがまだインストールされている場合、インストール先"
                "フォルダも候補に出ます。削除前に必ず中身を確認してください。"
            )
        else:
            note_text = (
                "1件ずつ順番に実行します。途中で確認画面が出る場合があります。"
                "中止ボタンは、実行中のアプリが終わってから効きます。"
            )
        note = QLabel(note_text)
        note.setObjectName("muted")
        note.setWordWrap(True)
        layout.addWidget(note)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel_button = QPushButton("キャンセル")
        cancel_button.clicked.connect(self.reject)
        buttons.addWidget(cancel_button)
        ok_button = QPushButton(
            f"{len(apps)}件の残骸を探す"
            if mode == "force"
            else f"{len(apps)}件をアンインストール"
        )
        ok_button.setDefault(True)
        ok_button.clicked.connect(self.accept)
        buttons.addWidget(ok_button)
        layout.addLayout(buttons)



class UninstallConfirmDialog(QDialog):
    def __init__(
        self,
        app: InstalledApp,
        parent=None,
        restore_default: bool = True,
    ):
        super().__init__(parent)
        self.setWindowTitle("アンインストールの確認")
        self.setMinimumWidth(460)
        layout = QVBoxLayout(self)

        title = QLabel(f"「{app.name}」をアンインストールしますか？")
        title.setObjectName("detailName")
        title.setWordWrap(True)
        layout.addWidget(title)

        meta = " / ".join(
            part
            for part in [
                app.publisher,
                f"バージョン {app.version}" if app.version else "",
                core.format_size(app.size_bytes),
            ]
            if part
        )
        meta_label = QLabel(meta)
        meta_label.setObjectName("muted")
        layout.addWidget(meta_label)

        self.quiet_check = QCheckBox("サイレントで実行する（画面を出さない）")
        can_quiet = bool(app.quiet_uninstall_string) or (
            "msiexec" in app.uninstall_string.lower()
        )
        self.quiet_check.setEnabled(can_quiet)
        if not can_quiet:
            self.quiet_check.setText(
                "サイレントで実行する（このアプリは未対応）"
            )
        layout.addWidget(self.quiet_check)

        self.scan_check = QCheckBox("終了後に残骸（残ったフォルダや設定）を探す")
        self.scan_check.setChecked(True)
        layout.addWidget(self.scan_check)

        self.restore_check = QCheckBox(
            "削除前に復元ポイントを作成する（要管理者権限）"
        )
        self.restore_check.setChecked(restore_default)
        layout.addWidget(self.restore_check)

        note = QLabel(
            "アンインストーラーが起動します。途中で確認画面が出る場合があります。"
        )
        note.setObjectName("muted")
        note.setWordWrap(True)
        layout.addWidget(note)

        buttons = QHBoxLayout()
        buttons.addStretch()
        cancel = QPushButton("キャンセル")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        ok = QPushButton("アンインストール")
        ok.setObjectName("primary")
        ok.clicked.connect(self.accept)
        buttons.addWidget(ok)
        layout.addLayout(buttons)


# 🧪 実行中プロセス・サービスの停止確認ダイアログ


class RuntimeStopDialog(QDialog):
    def __init__(
        self,
        app: InstalledApp,
        processes: list[core.RunningProcess],
        services: list[core.WindowsService],
        parent=None,
        title_label: str = "",
    ):
        super().__init__(parent)
        label = title_label or f"「{app.name}」"
        self.setWindowTitle(f"実行中のプロセスとサービス - {label}")
        self.resize(720, 420)
        layout = QVBoxLayout(self)

        parts = []
        if services:
            parts.append(f"サービス {len(services)} 件")
        if processes:
            parts.append(f"プロセス {len(processes)} 件")
        title = QLabel(f"{label}の{'と'.join(parts)}が残っています")
        title.setObjectName("detailName")
        layout.addWidget(title)

        note = QLabel(
            "強制削除の前に、サービスは停止して削除し、プロセスは終了します。"
            "サービスの登録は .reg バックアップを作ってから削除します。"
            "保存していない作業がある場合はキャンセルして、"
            "先にアプリ側で保存してください。"
        )
        note.setObjectName("muted")
        note.setWordWrap(True)
        layout.addWidget(note)

        table = QTableWidget(0, 4)
        table.setHorizontalHeaderLabels(["種類", "名前", "状態 / PID", "パス"])
        table.verticalHeader().setVisible(False)
        table.setEditTriggers(QTableWidget.NoEditTriggers)
        table.setSelectionBehavior(QTableWidget.SelectRows)
        header = table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.Interactive)
        header.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.Stretch)
        table.setColumnWidth(1, 230)

        state_labels = {
            "running": "実行中",
            "stopped": "停止中",
            "starting": "開始中",
            "stopping": "停止処理中",
            "paused": "一時停止",
        }
        for service in services:
            row = table.rowCount()
            table.insertRow(row)
            table.setItem(row, 0, QTableWidgetItem("サービス"))
            table.setItem(row, 1, QTableWidgetItem(service.label))
            state_text = state_labels.get(service.state, service.state or "-")
            if service.start_mode:
                state_text += f"（{service.start_mode}）"
            table.setItem(row, 2, QTableWidgetItem(state_text))
            path = service.service_dll or service.binary_path
            path_item = QTableWidgetItem(path)
            path_item.setToolTip(path)
            table.setItem(row, 3, path_item)
        for process in processes:
            row = table.rowCount()
            table.insertRow(row)
            table.setItem(row, 0, QTableWidgetItem("プロセス"))
            table.setItem(row, 1, QTableWidgetItem(process.name))
            table.setItem(row, 2, QTableWidgetItem(f"PID {process.pid}"))
            path_item = QTableWidgetItem(process.exe_path)
            path_item.setToolTip(process.exe_path)
            table.setItem(row, 3, path_item)
        layout.addWidget(table)

        buttons = QHBoxLayout()
        buttons.addStretch()
        cancel = QPushButton("キャンセル")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        ok = QPushButton("止めて続ける")
        ok.setObjectName("primary")
        ok.clicked.connect(self.accept)
        buttons.addWidget(ok)
        layout.addLayout(buttons)



# 📝 残骸スキャン結果ダイアログ


class HistoryDialog(QDialog):
    """削除履歴の確認画面。"""

    def __init__(self, entries: list[core.HistoryEntry], demo: bool = False, parent=None):
        super().__init__(parent)
        self.entries = entries
        self.demo = demo
        self.setWindowTitle("削除履歴")
        self.resize(820, 520)
        layout = QVBoxLayout(self)

        title = QLabel(f"削除履歴（{len(entries)} 件）")
        title.setObjectName("detailName")
        layout.addWidget(title)

        note = QLabel(
            "アンインストール・残骸削除・復元ポイントなどの記録です。"
            f"保存先: {core.default_history_path()}"
        )
        note.setObjectName("muted")
        note.setWordWrap(True)
        layout.addWidget(note)

        self.search = QLineEdit()
        self.search.setPlaceholderText("アプリ名・操作・詳細で検索")
        self.search.textChanged.connect(self._fill)
        layout.addWidget(self.search)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(
            ["日時", "操作", "アプリ", "詳細", "結果"]
        )
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setShowGrid(False)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.Interactive)
        header.setSectionResizeMode(3, QHeaderView.Stretch)
        header.setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.table.setColumnWidth(2, 180)
        layout.addWidget(self.table, stretch=1)

        buttons = QHBoxLayout()
        export_button = QPushButton("CSVで書き出す…")
        export_button.clicked.connect(self._export_csv)
        buttons.addWidget(export_button)
        folder_button = QPushButton("保存フォルダを開く")
        folder_button.clicked.connect(self._open_folder)
        buttons.addWidget(folder_button)
        clear_button = QPushButton("履歴を消去…")
        clear_button.clicked.connect(self._clear)
        buttons.addWidget(clear_button)
        buttons.addStretch(1)
        close_button = QPushButton("閉じる")
        close_button.clicked.connect(self.accept)
        buttons.addWidget(close_button)
        layout.addLayout(buttons)

        self._fill()

    def _visible_entries(self) -> list[core.HistoryEntry]:
        query = self.search.text().strip().lower()
        if not query:
            return self.entries
        return [
            entry
            for entry in self.entries
            if query
            in " ".join(
                [
                    entry.display_time,
                    entry.action,
                    entry.app_name,
                    entry.detail,
                    entry.result,
                ]
            ).lower()
        ]

    def _fill(self) -> None:
        entries = self._visible_entries()
        self.table.setRowCount(len(entries))
        for row, entry in enumerate(entries):
            values = [
                entry.display_time,
                entry.action,
                entry.app_name,
                entry.detail,
                entry.result,
            ]
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if entry.result in ("失敗", "未完了", "一部失敗"):
                    item.setForeground(QColor("#c62828"))
                self.table.setItem(row, column, item)

    def _export_csv(self) -> None:
        path, _filter = QFileDialog.getSaveFileName(
            self,
            "削除履歴を書き出す",
            "mabu-uninstaller-history.csv",
            "CSVファイル (*.csv)",
        )
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8-sig", newline="") as handle:
                handle.write(core.history_to_csv(self._visible_entries()))
        except OSError as exc:
            QMessageBox.warning(self, "書き出し", f"保存できませんでした。\n{exc}")
            return
        QMessageBox.information(self, "書き出し", "CSVを保存しました。")

    def _open_folder(self) -> None:
        folder = os.path.dirname(core.default_history_path())
        os.makedirs(folder, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(folder))

    def _clear(self) -> None:
        if self.demo:
            QMessageBox.information(
                self, "デモモード", "デモモードのため、実際の消去は行いません。"
            )
            return
        answer = QMessageBox.question(
            self,
            "履歴の消去",
            "削除履歴をすべて消去しますか？\nこの操作は取り消せません。",
        )
        if answer != QMessageBox.Yes:
            return
        try:
            core.clear_history()
        except OSError as exc:
            QMessageBox.warning(self, "履歴の消去", f"消去できませんでした。\n{exc}")
            return
        self.entries = []
        self._fill()



class LeftoverDialog(QDialog):
    changed = Signal()

    def __init__(
        self,
        app: InstalledApp,
        items: list[LeftoverItem],
        demo: bool = False,
        parent=None,
        title_label: str = "",
        history_recorder=None,
    ):
        super().__init__(parent)
        self.app = app
        self.items = items
        self.demo = demo
        self.history_recorder = history_recorder
        self.title_label = title_label or f"「{app.name}」"
        self.setWindowTitle(f"残骸が見つかりました - {self.title_label}")
        self.resize(820, 520)
        layout = QVBoxLayout(self)

        title = QLabel(
            f"{self.title_label}の残骸が {len(items)} 件見つかりました"
        )
        title.setObjectName("detailName")
        layout.addWidget(title)

        note = QLabel(
            "削除したいものにチェックを入れてください。ファイルとフォルダは"
            "ゴミ箱へ送り、レジストリ・スタートアップ・タスクは"
            "バックアップを作ってから削除します。"
            "確信度「中」は中身を確認してから選んでください。"
        )
        note.setObjectName("muted")
        note.setWordWrap(True)
        layout.addWidget(note)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(
            ["", "種類", "場所", "理由", "確信度 / サイズ"]
        )
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Fixed)
        header.setSectionResizeMode(1, QHeaderView.Fixed)
        header.setSectionResizeMode(2, QHeaderView.Stretch)
        header.setSectionResizeMode(3, QHeaderView.Fixed)
        header.setSectionResizeMode(4, QHeaderView.Fixed)
        self.table.setColumnWidth(0, 36)
        self.table.setColumnWidth(1, 96)
        self.table.setColumnWidth(3, 210)
        self.table.setColumnWidth(4, 110)
        self.table.setWordWrap(True)
        layout.addWidget(self.table)
        self._fill()

        select_row = QHBoxLayout()
        all_button = QPushButton("すべて選択")
        all_button.clicked.connect(lambda: self._set_all(True))
        select_row.addWidget(all_button)
        high_button = QPushButton("確信度「高」だけ選択")
        high_button.clicked.connect(self._select_high_only)
        select_row.addWidget(high_button)
        none_button = QPushButton("選択を外す")
        none_button.clicked.connect(lambda: self._set_all(False))
        select_row.addWidget(none_button)
        select_row.addStretch()
        self.summary_label = QLabel("")
        self.summary_label.setObjectName("muted")
        select_row.addWidget(self.summary_label)
        layout.addLayout(select_row)

        buttons = QHBoxLayout()
        buttons.addStretch()
        close = QPushButton("閉じる")
        close.clicked.connect(self.accept)
        buttons.addWidget(close)
        self.delete_button = QPushButton("チェックしたものを削除")
        self.delete_button.setObjectName("primary")
        self.delete_button.clicked.connect(self._delete_selected)
        buttons.addWidget(self.delete_button)
        layout.addLayout(buttons)

        self.table.itemChanged.connect(lambda _item: self._update_summary())
        self._update_summary()

    # 🎨 表の表示

    def _fill(self) -> None:
        self.table.setRowCount(0)
        for item in self.items:
            row = self.table.rowCount()
            self.table.insertRow(row)
            check = QTableWidgetItem()
            check.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
            check.setCheckState(Qt.Checked if item.checked else Qt.Unchecked)
            check.setData(Qt.UserRole, item)
            self.table.setItem(row, 0, check)
            self.table.setItem(row, 1, QTableWidgetItem(item.kind_label))
            path_item = QTableWidgetItem(item.path)
            path_item.setToolTip(item.path)
            self.table.setItem(row, 2, path_item)
            self.table.setItem(row, 3, QTableWidgetItem(item.reason))
            size_text = core.format_size(item.size_bytes)
            self.table.setItem(
                row,
                4,
                QTableWidgetItem(
                    item.confidence_label
                    + (f" / {size_text}" if size_text != "-" else "")
                ),
            )
        self.table.resizeRowsToContents()

    def _checked_items(self) -> list[LeftoverItem]:
        result = []
        for row in range(self.table.rowCount()):
            cell = self.table.item(row, 0)
            if cell and cell.checkState() == Qt.Checked:
                result.append(cell.data(Qt.UserRole))
        return result

    def _set_all(self, checked: bool) -> None:
        for row in range(self.table.rowCount()):
            cell = self.table.item(row, 0)
            if cell:
                cell.setCheckState(Qt.Checked if checked else Qt.Unchecked)
        self._update_summary()

    def _select_high_only(self) -> None:
        for row in range(self.table.rowCount()):
            cell = self.table.item(row, 0)
            if cell:
                item = cell.data(Qt.UserRole)
                cell.setCheckState(
                    Qt.Checked if item.confidence == "high" else Qt.Unchecked
                )
        self._update_summary()

    def _update_summary(self) -> None:
        checked = self._checked_items()
        total = sum(item.size_bytes for item in checked)
        text = f"選択中 {len(checked)} 件"
        if total > 0:
            text += f"（{core.format_size(total)}）"
        self.summary_label.setText(text)
        self.delete_button.setEnabled(bool(checked))

    # 📌 片付けの実行

    def _delete_selected(self) -> None:
        checked = self._checked_items()
        if not checked:
            return
        if self.demo:
            QMessageBox.information(
                self,
                "デモモード",
                "デモモードのため、実際の削除は行いません。",
            )
            return
        answer = QMessageBox.question(
            self,
            "片付けの確認",
            f"{len(checked)} 件を片付けます。\n"
            "ファイルとフォルダはゴミ箱へ送られ、レジストリ・スタートアップ・"
            "タスクはバックアップ後に削除されます。よろしいですか？",
        )
        if answer != QMessageBox.Yes:
            return

        file_paths = [
            i.path
            for i in checked
            if i.kind in ("folder", "file", "shortcut")
        ]
        registry_items = [i for i in checked if i.kind == "registry"]
        startup_items = [i for i in checked if i.kind == "startup"]
        task_items = [i for i in checked if i.kind == "task"]
        succeeded: list[LeftoverItem] = []
        failures: list[str] = []

        if file_paths:
            # 🧪 保護対象が混ざっていないか最後に確認する
            safe_paths = [p for p in file_paths if not core.is_protected(p)]
            for path in file_paths:
                if path not in safe_paths:
                    failures.append(f"{path}（保護対象のため除外）")
            if safe_paths:
                ok, error = core.send_to_recycle_bin(safe_paths)
                if ok:
                    succeeded.extend(
                        i for i in checked if i.path in safe_paths
                    )
                else:
                    failures.append(error)

        backup_dir = os.path.join(
            os.path.expanduser("~"), "Documents", "MabuUninstaller", "backups"
        )
        for item in registry_items:
            hive, subkey = core.parse_registry_item_path(item)
            try:
                core.backup_registry_key(
                    hive, subkey, item.registry_view, backup_dir
                )
                core.delete_registry_key(hive, subkey, item.registry_view)
                succeeded.append(item)
            except Exception as exc:
                failures.append(
                    f"{item.path}（{exc}）"
                    + ("" if is_admin() else " 管理者で再起動すると消せる場合があります")
                )

        for item in startup_items:
            try:
                core.delete_startup_entry(
                    item.registry_hive,
                    item.registry_key,
                    item.registry_value_name,
                    item.registry_view,
                    backup_dir=backup_dir,
                )
                succeeded.append(item)
            except Exception as exc:
                failures.append(
                    f"{item.path}（{exc}）"
                    + ("" if is_admin() else " 管理者で再起動すると消せる場合があります")
                )

        for item in task_items:
            try:
                core.delete_scheduled_task(
                    core.ScheduledTask(
                        name=item.task_name, task_path=item.task_path
                    ),
                    backup_dir=backup_dir,
                )
                succeeded.append(item)
            except Exception as exc:
                failures.append(
                    f"{item.path}（{exc}）"
                    + ("" if is_admin() else " 管理者で再起動すると消せる場合があります")
                )

        if succeeded:
            self.items = [i for i in self.items if i not in succeeded]
            self._fill()
            self._update_summary()
            self.changed.emit()
        if self.history_recorder is not None and (succeeded or failures):
            kinds: dict[str, int] = {}
            for item in succeeded:
                kinds[item.kind_label] = kinds.get(item.kind_label, 0) + 1
            detail_parts = [
                f"{label}{count}件" for label, count in kinds.items()
            ]
            total_size = sum(item.size_bytes for item in succeeded)
            if total_size:
                detail_parts.append(f"合計 {core.format_size(total_size)}")
            if failures:
                detail_parts.append(f"失敗{len(failures)}件")
            self.history_recorder(
                "残骸削除",
                self.title_label.strip("「」"),
                "、".join(detail_parts),
                "成功" if succeeded and not failures else "一部失敗",
            )
        message = f"{len(succeeded)} 件を片付けました。"
        if (registry_items or startup_items or task_items) and succeeded:
            message += f"\nバックアップ: {backup_dir}"
        if failures:
            message += "\n\n失敗:\n" + "\n".join(failures)
        QMessageBox.information(self, "片付け結果", message)


# 📌 メインウィンドウ


class MainWindow(QMainWindow):
    def __init__(
        self,
        demo: bool = False,
        pending_path: str = "",
        pending_action: str = "",
    ):
        super().__init__()
        self.demo = demo or sys.platform != "win32"
        self.apps: list[InstalledApp] = []
        self.filtered: list[InstalledApp] = []
        self.icon_provider = QFileIconProvider()
        self.icon_queue: list[tuple[int, InstalledApp]] = []
        self.worker: UninstallWorker | None = None
        self.progress: QProgressDialog | None = None
        self.view_mode = "desktop"  # desktop / store
        self.pending_path = pending_path
        self.pending_action = pending_action
        self.load_worker: StoreLoadWorker | None = None
        self.size_queue: list[tuple[int, InstalledApp]] = []

        self.setWindowTitle(core.APP_NAME)
        self.setWindowIcon(load_app_icon())
        self.resize(780, 560)
        self.settings = QSettings("Mabu", "MabuUninstaller")
        geometry = self.settings.value("geometry")
        if geometry:
            self.restoreGeometry(geometry)
        self.theme = str(self.settings.value("theme", "light"))
        self._apply_theme(self.theme, save=False)
        self.actions: dict[str, QAction] = {}

        self._build_menu()
        self._build_ui()
        self._build_shortcuts()
        self.reload()
        if self.pending_path:
            QTimer.singleShot(350, self._handle_pending_path)

    # 🎨 画面構築

    def _apply_theme(self, theme: str, save: bool = True) -> None:
        self.theme = theme if theme in ("light", "dark") else "light"
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(DARK_STYLE if self.theme == "dark" else LIGHT_STYLE)
        if save:
            self.settings.setValue("theme", self.theme)

    def _make_action(
        self, key: str, text: str, handler, shortcut: str = ""
    ) -> QAction:
        action = QAction(text, self)
        if shortcut:
            action.setShortcut(QKeySequence(shortcut))
        action.triggered.connect(handler)
        self.actions[key] = action
        return action

    def _build_menu(self) -> None:
        # 📁 ファイル
        file_menu = self.menuBar().addMenu("ファイル")
        file_menu.addAction(
            self._make_action(
                "export", "一覧を書き出す…", self.export_list, "Ctrl+E"
            )
        )
        file_menu.addAction(
            self._make_action(
                "history", "削除履歴…", self.show_history, "Ctrl+H"
            )
        )
        if sys.platform == "win32" and not is_admin():
            file_menu.addAction(
                self._make_action(
                    "admin", "管理者で再起動", self._restart_as_admin
                )
            )
        file_menu.addSeparator()
        self.context_menu_action = QAction(
            "エクスプローラーの右クリックメニューに追加", self
        )
        self.context_menu_action.setCheckable(True)
        self.context_menu_action.setChecked(
            core.is_context_menu_registered()
        )
        self.context_menu_action.setEnabled(sys.platform == "win32")
        self.context_menu_action.toggled.connect(
            self._toggle_context_menu
        )
        file_menu.addAction(self.context_menu_action)
        file_menu.addSeparator()
        file_menu.addAction(
            self._make_action("quit", "終了", self.close, "Ctrl+Q")
        )

        # 💡 操作（右クリックメニューと同じ並び）
        action_menu = self.menuBar().addMenu("操作")
        for action in self._app_actions():
            if action is None:
                action_menu.addSeparator()
            else:
                action_menu.addAction(action)

        # 🎨 表示
        view_menu = self.menuBar().addMenu("表示")
        mode_group = QActionGroup(self)
        self.mode_actions: dict[str, QAction] = {}
        for key, label in (
            ("desktop", "デスクトッププログラム"),
            ("store", "Microsoft Storeアプリ"),
        ):
            mode_action = QAction(label, self)
            mode_action.setCheckable(True)
            mode_action.setChecked(self.view_mode == key)
            mode_action.triggered.connect(
                lambda _checked=False, k=key: self.set_view_mode(k)
            )
            mode_group.addAction(mode_action)
            view_menu.addAction(mode_action)
            self.mode_actions[key] = mode_action
        view_menu.addSeparator()
        view_menu.addAction(
            self._make_action("reload", "再読み込み", self.reload, "F5")
        )
        view_menu.addSeparator()
        self.system_check = QAction("システムコンポーネントも表示", self)
        self.system_check.setCheckable(True)
        self.system_check.setChecked(
            bool(self.settings.value("show_system", False, type=bool))
        )
        self.system_check.toggled.connect(self.reload)
        view_menu.addAction(self.system_check)
        self.updates_check = QAction("更新プログラムも表示", self)
        self.updates_check.setCheckable(True)
        self.updates_check.setChecked(
            bool(self.settings.value("show_updates", False, type=bool))
        )
        self.updates_check.toggled.connect(self.reload)
        view_menu.addAction(self.updates_check)
        view_menu.addSeparator()
        color_menu = view_menu.addMenu("配色")
        color_group = QActionGroup(self)
        for key, label in (("light", "ライト"), ("dark", "ダーク")):
            color_action = QAction(label, self)
            color_action.setCheckable(True)
            color_action.setChecked(self.theme == key)
            color_action.triggered.connect(
                lambda _checked=False, k=key: self._apply_theme(k)
            )
            color_group.addAction(color_action)
            color_menu.addAction(color_action)

        # 💡 ヘルプ
        help_menu = self.menuBar().addMenu("ヘルプ")
        help_menu.addAction(
            self._make_action("usage", "使い方", self.show_usage)
        )
        help_menu.addAction(
            self._make_action("about", "バージョン情報", self.show_about)
        )

    def _app_actions(self) -> list[QAction | None]:
        """操作メニューと右クリックメニューで共用する項目一覧。"""
        if "uninstall" not in self.actions:
            self._make_action(
                "uninstall", "アンインストール…", self.uninstall_selected
            )
            self._make_action(
                "force", "強制削除（残骸スキャン）…",
                self.scan_selected_leftovers,
            )
            self._make_action(
                "remove_entry", "一覧からエントリを削除…",
                self.remove_entry_selected,
            )
            self._make_action(
                "registry", "レジストリエントリを開く", self.open_registry
            )
            self._make_action(
                "folder", "インストールフォルダを開く", self.open_folder
            )
            self._make_action(
                "website", "Webサイトを開く", self.open_website
            )
            self._make_action(
                "google", "Googleで検索", self.search_google
            )
            self._make_action(
                "properties", "プロパティ", self.show_properties
            )
        return [
            self.actions["uninstall"],
            self.actions["force"],
            self.actions["remove_entry"],
            None,
            self.actions["registry"],
            self.actions["folder"],
            self.actions["website"],
            self.actions["google"],
            None,
            self.actions["properties"],
        ]

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # 🎨 プログラム一覧（3列だけのコンパクト表示）
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(
            ["プログラム名", "サイズ", "インストール日"]
        )
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(24)
        self.table.setIconSize(self.table.iconSize())
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.ExtendedSelection)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setShowGrid(False)
        self.table.setSortingEnabled(True)
        self.table.sortByColumn(0, Qt.AscendingOrder)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._context_menu)
        self.table.itemSelectionChanged.connect(self._update_actions)
        self.table.doubleClicked.connect(
            lambda _index: self.uninstall_selected()
        )
        self.table.installEventFilter(self)
        header_view = self.table.horizontalHeader()
        header_view.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        header_view.setSectionResizeMode(0, QHeaderView.Stretch)
        header_view.setSectionResizeMode(1, QHeaderView.Interactive)
        header_view.setSectionResizeMode(2, QHeaderView.Interactive)
        self.table.setColumnWidth(1, 110)
        self.table.setColumnWidth(2, 130)
        layout.addWidget(self.table, stretch=1)

        # 💡 下部バー: 左に検索、右に件数と合計サイズ
        bottom = QWidget()
        bottom.setObjectName("bottomBar")
        bottom_layout = QHBoxLayout(bottom)
        bottom_layout.setContentsMargins(8, 6, 10, 6)
        bottom_layout.setSpacing(12)
        self.search = QLineEdit()
        self.search.setPlaceholderText("プログラム名を入力して検索")
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(340)
        self.search.setMaximumWidth(420)
        self.search.textChanged.connect(self.apply_filter)
        self.search.returnPressed.connect(self.uninstall_selected)
        bottom_layout.addWidget(self.search)
        bottom_layout.addStretch()
        self.status_label = QLabel("読み込み中…")
        self.status_label.setObjectName("status")
        bottom_layout.addWidget(self.status_label)
        layout.addWidget(bottom)

        # 💡 アイコンは少しずつ後付けする（件数が多いときの固まり防止）
        self.icon_timer = QTimer(self)
        self.icon_timer.setInterval(10)
        self.icon_timer.timeout.connect(self._load_some_icons)
        # 💡 Storeアプリのサイズも少しずつ後付けする
        self.size_timer = QTimer(self)
        self.size_timer.setInterval(10)
        self.size_timer.timeout.connect(self._load_some_sizes)

    def _build_shortcuts(self) -> None:
        QShortcut(QKeySequence("Ctrl+F"), self, self.search.setFocus)
        QShortcut(QKeySequence("Ctrl+Tab"), self, self.toggle_view_mode)

    def set_view_mode(self, mode: str) -> None:
        if mode == self.view_mode:
            return
        self.view_mode = mode
        for key, action in self.mode_actions.items():
            action.setChecked(key == mode)
        self.updates_check.setEnabled(mode == "desktop")
        self.search.clear()
        self.reload()

    def toggle_view_mode(self) -> None:
        self.set_view_mode(
            "store" if self.view_mode == "desktop" else "desktop"
        )

    def set_status(self, message: str) -> None:
        self.status_label.setText(message)

    # 📁 一覧の読み込みと表示

    def reload(self) -> None:
        self.settings.setValue("show_system", self.system_check.isChecked())
        self.settings.setValue("show_updates", self.updates_check.isChecked())
        if self.view_mode == "store":
            if self.demo:
                self.apps = core.demo_store_apps()
                self.apply_filter()
                return
            if self.load_worker is not None and self.load_worker.isRunning():
                return
            self.set_status("Microsoft Storeアプリを読み込み中…")
            self.load_worker = StoreLoadWorker(
                include_system=self.system_check.isChecked()
            )
            self.load_worker.finished_with.connect(self._store_loaded)
            self.load_worker.start()
            return
        if self.demo:
            self.apps = core.demo_apps()
        else:
            self.apps = core.load_installed_apps(
                include_system=self.system_check.isChecked(),
                include_updates=self.updates_check.isChecked(),
            )
        self.apply_filter()

    def _store_loaded(self, apps: list, error: str) -> None:
        if error:
            QMessageBox.warning(
                self,
                "Microsoft Storeアプリ",
                f"一覧を取得できませんでした。\n{error}",
            )
            self.apps = []
        else:
            self.apps = apps
        if self.view_mode == "store":
            self.apply_filter()

    def apply_filter(self) -> None:
        query = self.search.text().strip().lower()
        if query:
            self.filtered = [
                app
                for app in self.apps
                if query in app.name.lower()
                or query in app.publisher.lower()
                or query in app.version.lower()
                or query in app.package_full_name.lower()
            ]
        else:
            self.filtered = list(self.apps)
        self._fill_table()
        self._update_status()

    def _update_status(self) -> None:
        total_size = sum(app.size_bytes for app in self.filtered)
        if len(self.filtered) != len(self.apps):
            message = (
                f"{len(self.filtered)} / {len(self.apps)} プログラム、"
                f"合計 {core.format_size(total_size)}"
            )
        else:
            message = (
                f"{len(self.filtered)} プログラム、"
                f"合計 {core.format_size(total_size)}"
            )
        if self.view_mode == "store":
            message = "Microsoft Store: " + message
        if self.demo:
            message += "（デモ）"
        elif sys.platform == "win32" and is_admin():
            message += "（管理者）"
        self.set_status(message)

    def _is_recent(self, app: InstalledApp) -> bool:
        """最近入れた（14日以内）アプリかどうか。オレンジ強調用。"""
        if not app.install_date:
            return False
        try:
            installed = date.fromisoformat(app.install_date)
        except ValueError:
            return False
        return date.today() - timedelta(days=14) <= installed <= date.today()

    def _fill_table(self) -> None:
        self.table.setSortingEnabled(False)
        self.table.setRowCount(0)
        self.icon_queue = []
        self.size_queue = []
        recent_brush = QBrush(QColor("#e67e22"))
        for app in self.filtered:
            row = self.table.rowCount()
            self.table.insertRow(row)
            name_item = SortableItem(app.name)
            name_item.setData(Qt.UserRole, app)
            tooltip_parts = [
                app.name,
                app.publisher,
                f"バージョン {app.version}" if app.version else "",
                app.install_location,
            ]
            name_item.setToolTip(
                "\n".join(part for part in tooltip_parts if part)
            )
            size_item = SortableItem(
                core.format_size(app.size_bytes), sort_value=app.size_bytes
            )
            size_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            date_item = SortableItem(
                app.install_date or "-", sort_value=app.install_date
            )
            if self._is_recent(app):
                for item in (name_item, size_item, date_item):
                    item.setForeground(recent_brush)
                font = QFont(name_item.font())
                font.setBold(True)
                name_item.setFont(font)
            self.table.setItem(row, 0, name_item)
            self.table.setItem(row, 1, size_item)
            self.table.setItem(row, 2, date_item)
            if not self.demo:
                self.icon_queue.append((row, app))
                if app.is_store and app.size_kb == 0 and app.install_location:
                    self.size_queue.append((row, app))
        self.table.setSortingEnabled(True)
        if self.table.rowCount():
            self.table.selectRow(0)
        if self.icon_queue:
            self.icon_timer.start()
        if self.size_queue:
            self.size_timer.start()
        self._update_actions()

    def _load_some_icons(self) -> None:
        from PySide6.QtCore import QFileInfo

        for _ in range(25):
            if not self.icon_queue:
                self.icon_timer.stop()
                return
            row, app = self.icon_queue.pop(0)
            if row >= self.table.rowCount():
                continue
            name_item = self.table.item(row, 0)
            if name_item is None or name_item.data(Qt.UserRole) is not app:
                continue
            exe_path = core.guess_exe_path(app)
            if exe_path and os.path.exists(exe_path):
                icon = self.icon_provider.icon(QFileInfo(exe_path))
                if not icon.isNull():
                    name_item.setIcon(icon)

    def _load_some_sizes(self) -> None:
        # 💡 Storeアプリはサイズ情報がないためフォルダから測る（読めない場合は - のまま）
        for _ in range(3):
            if not self.size_queue:
                self.size_timer.stop()
                self._update_status()
                return
            row, app = self.size_queue.pop(0)
            if app.size_kb == 0 and os.path.isdir(app.install_location):
                size = core.folder_size(app.install_location)
                if size > 0:
                    app.size_kb = max(1, size // 1024)
            if row < self.table.rowCount():
                name_item = self.table.item(row, 0)
                size_item = self.table.item(row, 1)
                if (
                    name_item is not None
                    and name_item.data(Qt.UserRole) is app
                    and isinstance(size_item, SortableItem)
                ):
                    size_item.setText(core.format_size(app.size_bytes))
                    size_item.sort_value = app.size_bytes

    def selected_app(self) -> InstalledApp | None:
        apps = self.selected_apps()
        return apps[0] if apps else None

    def selected_apps(self) -> list[InstalledApp]:
        rows = sorted(
            {item.row() for item in self.table.selectedItems()}
        )
        apps: list[InstalledApp] = []
        for row in rows:
            name_item = self.table.item(row, 0)
            if name_item is not None:
                app = name_item.data(Qt.UserRole)
                if app is not None:
                    apps.append(app)
        return core.dedupe_apps(apps)

    def _update_actions(self) -> None:
        apps = self.selected_apps()
        app = apps[0] if apps else None
        has_app = app is not None
        single = len(apps) == 1
        can_uninstall = any(
            bool(item.uninstall_string) and not item.no_remove
            for item in apps
        )
        states = {
            "uninstall": can_uninstall,
            "force": has_app,
            "remove_entry": single and bool(app.registry_path),
            "registry": single and bool(app.registry_path),
            "folder": single,
            "website": single
            and bool(app.url_info_about or app.help_link),
            "google": single,
            "properties": single,
        }
        for key, enabled in states.items():
            if key in self.actions:
                self.actions[key].setEnabled(bool(enabled))
        if "uninstall" in self.actions:
            if len(apps) > 1:
                self.actions["uninstall"].setText(
                    f"アンインストール（{len(apps)}件を一括）…"
                )
            else:
                self.actions["uninstall"].setText("アンインストール…")
        if "force" in self.actions:
            if len(apps) > 1:
                self.actions["force"].setText(
                    f"強制削除（{len(apps)}件の残骸をまとめて掃除）…"
                )
            else:
                self.actions["force"].setText(
                    "強制削除（残骸スキャン）…"
                )
        if len(apps) > 1:
            total = sum(item.size_bytes for item in apps)
            self.set_status(
                f"{len(apps)} 件選択中（合計 {core.format_size(total)}）"
                " — Enter / Delete で一括アンインストール、右クリックで一括強制削除"
            )

    def _context_menu(self, position) -> None:
        if self.selected_app() is None:
            return
        menu = QMenu(self)
        for action in self._app_actions():
            if action is None:
                menu.addSeparator()
            else:
                menu.addAction(action)
        menu.exec(self.table.viewport().mapToGlobal(position))

    # 📌 キー操作（タイプして検索、Enterで削除）

    def eventFilter(self, watched, event) -> bool:
        if watched is self.table and event.type() == QEvent.KeyPress:
            key = event.key()
            if key in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Delete):
                self.uninstall_selected()
                return True
            if key == Qt.Key_Escape:
                self.search.clear()
                return True
            if key == Qt.Key_Backspace:
                self.search.setText(self.search.text()[:-1])
                return True
            text = event.text()
            if (
                text
                and text.isprintable()
                and not event.modifiers()
                & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier)
            ):
                self.search.setText(self.search.text() + text)
                return True
        return super().eventFilter(watched, event)

    # 📌 エントリ削除・検索・プロパティ

    def remove_entry_selected(self) -> None:
        app = self.selected_app()
        if app is None or not app.registry_path:
            return
        if self.demo:
            QMessageBox.information(
                self, "デモモード", "デモモードのため、実際の削除は行いません。"
            )
            return
        answer = QMessageBox.question(
            self,
            "エントリの削除",
            f"「{app.name}」の一覧エントリだけを削除します。\n"
            "アプリ本体やファイルは消えません。"
            "すでに消えているのに一覧に残っている場合に使ってください。\n"
            "レジストリはバックアップしてから削除します。よろしいですか？",
        )
        if answer != QMessageBox.Yes:
            return
        backup_dir = os.path.join(
            os.path.expanduser("~"), "Documents", "MabuUninstaller", "backups"
        )
        subkey = f"{core.UNINSTALL_KEY}\\{app.registry_key}"
        try:
            core.backup_registry_key(
                app.registry_hive, subkey, app.registry_view, backup_dir
            )
            core.delete_registry_key(
                app.registry_hive, subkey, app.registry_view
            )
        except Exception as exc:
            QMessageBox.warning(
                self,
                "エントリの削除",
                f"削除できませんでした。\n{exc}"
                + (
                    ""
                    if is_admin()
                    else "\n「ファイル > 管理者で再起動」から起動し直すと"
                    "消せる場合があります。"
                ),
            )
            return
        self._record_history(
            "エントリ削除",
            app.name,
            "一覧エントリのみ削除（.regバックアップ付き）",
            "成功",
        )
        self.reload()
        self.set_status(f"エントリを削除しました: {app.name}")

    def search_google(self) -> None:
        app = self.selected_app()
        if app is None:
            return
        query = quote_plus(f"{app.name} {app.publisher}".strip())
        QDesktopServices.openUrl(
            QUrl(f"https://www.google.com/search?q={query}")
        )

    def show_properties(self) -> None:
        app = self.selected_app()
        if app is None:
            return
        dialog = QDialog(self)
        dialog.setWindowTitle(f"プロパティ - {app.name}")
        dialog.setMinimumWidth(520)
        layout = QVBoxLayout(dialog)
        form = QFormLayout()
        rows = [
            ("プログラム名", app.name),
            ("発行元", app.publisher or "-"),
            ("バージョン", app.version or "-"),
            ("サイズ", core.format_size(app.size_bytes)),
            ("インストール日", app.install_date or "-"),
            ("インストール先", app.install_location or "-"),
            ("種類", "Microsoft Storeアプリ" if app.is_store else "デスクトッププログラム"),
            ("パッケージ名", app.package_full_name or "-"),
            ("レジストリキー", app.registry_path or "-"),
            (
                "アンインストールコマンド",
                core.prepare_uninstall_command(app) or "-",
            ),
            (
                "サイレント用コマンド",
                core.prepare_uninstall_command(app, quiet=True) or "-",
            ),
        ]
        for label, value in rows:
            value_label = QLabel(value)
            value_label.setWordWrap(True)
            value_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
            form.addRow(label, value_label)
        layout.addLayout(form)
        close = QPushButton("閉じる")
        close.clicked.connect(dialog.accept)
        button_row = QHBoxLayout()
        button_row.addStretch()
        button_row.addWidget(close)
        layout.addLayout(button_row)
        dialog.exec()


    # 🚀 アンインストール

    # 💾 復元ポイント

    def _restore_point_default(self) -> bool:
        return bool(
            self.settings.value("restore_point_before_delete", True, type=bool)
        )

    def _set_restore_point_default(self, enabled: bool) -> None:
        self.settings.setValue("restore_point_before_delete", enabled)

    def _maybe_create_restore_point(self, app: InstalledApp) -> bool:
        """削除前に復元ポイントを作る。続行してよい場合は True。"""
        last_created = float(
            self.settings.value("restore_point_last_created", 0, type=float)
            or 0
        )
        if not self.demo and not core.should_create_restore_point(
            last_created, time.time()
        ):
            self.set_status(
                "24時間以内に作成済みの復元ポイントがあるため、"
                "作り直しは省略しました"
            )
            return True
        progress = QProgressDialog(
            "復元ポイントを作成しています…\n"
            "数十秒かかる場合があります。",
            None,
            0,
            0,
            self,
        )
        progress.setWindowTitle("復元ポイント")
        progress.setCancelButton(None)
        progress.setMinimumDuration(0)
        result: dict[str, object] = {}

        def on_finished(ok: bool, message: str) -> None:
            result["ok"] = ok
            result["message"] = message
            progress.close()

        worker = RestorePointWorker(app.name, demo=self.demo)
        worker.finished_with.connect(on_finished)
        worker.start()
        progress.exec()
        worker.wait(1000)
        if result.get("ok"):
            self.settings.setValue(
                "restore_point_last_created", time.time()
            )
            self.set_status(str(result.get("message", "")))
            self._record_history(
                "復元ポイント",
                app.name,
                core.restore_point_description(app.name),
                "成功",
            )
            return True
        message = str(
            result.get("message", "復元ポイントを作成できませんでした。")
        )
        if "24時間以内" in message:
            # ⚠️ 次回から同じ警告を繰り返さない
            self.settings.setValue(
                "restore_point_last_created", time.time()
            )
        self._record_history(
            "復元ポイント", app.name, message, "失敗"
        )
        answer = QMessageBox.question(
            self,
            "復元ポイントを作成できませんでした",
            f"{message}\n\n復元ポイントなしで削除を続けますか？",
        )
        return answer == QMessageBox.Yes


    def uninstall_selected(self) -> None:
        apps = self.selected_apps()
        if len(apps) > 1:
            self._uninstall_batch(apps)
            return
        app = self.selected_app()
        if app is None or not app.uninstall_string:
            return
        dialog = UninstallConfirmDialog(
            app, self, restore_default=self._restore_point_default()
        )
        if dialog.exec() != QDialog.Accepted:
            return
        self._set_restore_point_default(dialog.restore_check.isChecked())
        if dialog.restore_check.isChecked():
            if not self._maybe_create_restore_point(app):
                return
        command = core.prepare_uninstall_command(
            app, quiet=dialog.quiet_check.isChecked()
        )
        if not command:
            QMessageBox.warning(
                self, "実行できません", "アンインストールコマンドがありません。"
            )
            return
        self._pending_app = app
        self._scan_after = dialog.scan_check.isChecked()
        self.progress = QProgressDialog(
            f"「{app.name}」をアンインストールしています…\n"
            "確認画面が出た場合はそちらで操作してください。",
            None,
            0,
            0,
            self,
        )
        self.progress.setWindowTitle("アンインストール中")
        self.progress.setCancelButton(None)
        self.progress.setMinimumDuration(0)
        self.progress.show()
        self.worker = UninstallWorker(command, demo=self.demo)
        self.worker.finished_with.connect(self._uninstall_finished)
        self.worker.start()

    # 🚀 一括アンインストール

    def _uninstall_batch(self, apps: list[InstalledApp]) -> None:
        dialog = BatchConfirmDialog(
            apps, self, restore_default=self._restore_point_default()
        )
        if dialog.exec() != QDialog.Accepted:
            return
        self._set_restore_point_default(dialog.restore_check.isChecked())
        plan = core.prepare_batch_commands(
            apps, quiet=dialog.quiet_check.isChecked()
        )
        if not plan:
            QMessageBox.warning(
                self,
                "実行できません",
                "アンインストールできるアプリが選択に含まれていません。",
            )
            return
        if dialog.restore_check.isChecked():
            marker = InstalledApp(name=f"一括削除（{len(plan)}件）")
            if not self._maybe_create_restore_point(marker):
                return
        self._batch_plan = plan
        self._batch_scan_after = dialog.scan_check.isChecked()
        self.progress = QProgressDialog(
            f"一括アンインストール中…（全{len(plan)}件）",
            "現在のアプリが終わったら中止",
            0,
            len(plan),
            self,
        )
        self.progress.setWindowTitle("一括アンインストール中")
        self.progress.setMinimumDuration(0)
        self.progress.setAutoClose(False)
        self.progress.setAutoReset(False)
        self.batch_worker = BatchUninstallWorker(plan, demo=self.demo)
        self.batch_worker.progress_changed.connect(
            self._batch_progress
        )
        self.batch_worker.finished_with.connect(self._batch_finished)
        self.progress.canceled.connect(self.batch_worker.cancel)
        self.progress.show()
        self.batch_worker.start()

    def _batch_progress(self, index: int, total: int, name: str) -> None:
        if self.progress:
            self.progress.setValue(index - 1)
            self.progress.setLabelText(
                f"「{name}」をアンインストールしています…"
                f"（{index} / {total}件）\n"
                "確認画面が出た場合はそちらで操作してください。"
            )

    def _batch_finished(self, results: list, cancelled: bool) -> None:
        if self.progress:
            self.progress.close()
            self.progress = None
        plan = getattr(self, "_batch_plan", [])
        self.reload()
        remaining_keys = {app.dedupe_key() for app in self.apps}
        succeeded: list[str] = []
        failed: list[str] = []
        for app, code, error in results:
            if error:
                failed.append(f"{app.name}（起動失敗: {error}）")
            elif not self.demo and app.dedupe_key() in remaining_keys:
                failed.append(f"{app.name}（まだ一覧に残っています）")
            else:
                succeeded.append(app.name)
        for app, code, error in results:
            detail = " / ".join(
                part
                for part in [
                    f"バージョン {app.version}" if app.version else "",
                    core.format_size(app.size_bytes),
                ]
                if part
            )
            if error:
                result_label = "失敗"
                detail = f"{detail} / {error}".strip(" /")
            elif not self.demo and app.dedupe_key() in remaining_keys:
                result_label = "未完了"
            else:
                result_label = "成功"
            self._record_history(
                "一括アンインストール", app.name, detail, result_label
            )
        not_run = [
            app.name for app, _command in plan[len(results):]
        ]
        for name in not_run:
            self._record_history(
                "一括アンインストール", name, "中止により未実行", "中止"
            )
        lines = [f"完了: {len(succeeded)} 件"]
        if succeeded:
            lines.append("　" + "、".join(succeeded))
        if failed:
            lines.append(f"未完了: {len(failed)} 件")
            lines.extend(f"　{item}" for item in failed)
        if cancelled and not_run:
            lines.append(f"中止により未実行: {len(not_run)} 件")
            lines.append("　" + "、".join(not_run))
        QMessageBox.information(
            self, "一括アンインストール結果", "\n".join(lines)
        )
        if getattr(self, "_batch_scan_after", False) and results:
            self._open_batch_leftover_dialog(
                [app for app, _code, _error in results]
            )

    def _open_batch_leftover_dialog(
        self, apps: list[InstalledApp]
    ) -> None:
        if self.demo:
            item_lists = []
            for app in apps:
                item_lists.append(
                    [
                        LeftoverItem(
                            kind="folder",
                            path=rf"C:\Users\user\AppData\Roaming\{app.name}",
                            reason=f"{app.name}: AppData (Roaming) のフォルダ",
                            confidence="high",
                            checked=True,
                        )
                    ]
                )
            items = core.merge_leftover_items(item_lists)
        else:
            self.set_status("残骸をまとめてスキャンしています…")
            QApplication.processEvents()
            items = core.merge_leftover_items(
                [core.scan_leftovers(app) for app in apps]
            )
            self.apply_filter()
        if not items:
            QMessageBox.information(
                self,
                "残骸スキャン",
                "残骸らしいものは見つかりませんでした。きれいに消えています。",
            )
            return
        dialog = LeftoverDialog(
            apps[0],
            items,
            demo=self.demo,
            parent=self,
            title_label=f"{len(apps)}件のアプリ",
            history_recorder=self._record_history,
        )
        dialog.changed.connect(self.reload)
        dialog.exec()


    def _uninstall_finished(self, code: int, error: str) -> None:
        if self.progress:
            self.progress.close()
            self.progress = None
        app = getattr(self, "_pending_app", None)
        self.reload()
        if error:
            if app is not None:
                self._record_history(
                    "アンインストール", app.name, error, "失敗"
                )
            QMessageBox.warning(
                self,
                "アンインストールに失敗しました",
                f"アンインストーラーを起動できませんでした。\n{error}",
            )
            return
        still_present = app is not None and any(
            other.dedupe_key() == app.dedupe_key() for other in self.apps
        )
        if app is not None:
            detail = " / ".join(
                part
                for part in [
                    f"バージョン {app.version}" if app.version else "",
                    core.format_size(app.size_bytes),
                    "Microsoft Store" if app.is_store else "",
                ]
                if part
            )
            self._record_history(
                "アンインストール",
                app.name,
                detail,
                "未完了" if still_present and not self.demo else "成功",
            )
        if still_present and not self.demo:
            answer = QMessageBox.question(
                self,
                "まだ一覧に残っています",
                "アプリが一覧に残っています。アンインストールを中止したか、"
                "バックグラウンドで続行中の可能性があります。\n"
                "残骸スキャンを実行しますか？",
            )
            if answer == QMessageBox.Yes and app is not None:
                self._open_leftover_dialog(app, stop_processes=True)
            return
        if app is not None and getattr(self, "_scan_after", False):
            self._open_leftover_dialog(app, stop_processes=True)
        else:
            QMessageBox.information(
                self, "完了", "アンインストールが終了しました。"
            )

    # 📌 残骸スキャン

    def scan_selected_leftovers(self) -> None:
        apps = self.selected_apps()
        if len(apps) > 1:
            self._force_delete_batch(apps)
            return
        app = self.selected_app()
        if app is None:
            return
        box = QMessageBox(self)
        box.setWindowTitle("強制削除（残骸スキャン）")
        box.setIcon(QMessageBox.Question)
        box.setText(
            f"「{app.name}」の残骸候補を探します。\n"
            "アプリがまだインストールされている場合、インストール先フォルダも"
            "候補に出ます。削除前に必ず中身を確認してください。"
        )
        restore_check = QCheckBox(
            "削除前に復元ポイントを作成する（要管理者権限）"
        )
        restore_check.setChecked(self._restore_point_default())
        box.setCheckBox(restore_check)
        box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        if box.exec() != QMessageBox.Yes:
            return
        self._set_restore_point_default(restore_check.isChecked())
        if restore_check.isChecked():
            if not self._maybe_create_restore_point(app):
                return
        if not self._stop_app_runtime(app):
            return
        self._open_leftover_dialog(app)

    def _force_delete_batch(self, apps: list[InstalledApp]) -> None:
        dialog = BatchConfirmDialog(
            apps,
            self,
            restore_default=self._restore_point_default(),
            mode="force",
        )
        if dialog.exec() != QDialog.Accepted:
            return
        self._set_restore_point_default(dialog.restore_check.isChecked())
        if dialog.restore_check.isChecked():
            marker = InstalledApp(name=f"一括強制削除（{len(apps)}件）")
            if not self._maybe_create_restore_point(marker):
                return
        if not self._stop_apps_runtime(apps):
            return
        self._open_batch_leftover_dialog(apps)

    def _stop_app_runtime(self, app: InstalledApp) -> bool:
        return self._stop_apps_runtime([app])

    def _stop_apps_runtime(self, apps: list[InstalledApp]) -> bool:
        """強制削除の前に、全アプリ分のサービスとプロセスを確認して止める。

        サービスは停止して削除（.reg バックアップ付き）、プロセスは終了。
        続けてよい場合は True、キャンセルされた場合は False。
        """
        if self.demo:
            processes = []
            services = []
            for index, app in enumerate(apps):
                processes.append(
                    core.RunningProcess(
                        pid=4242 + index * 2,
                        name=f"{app.name}.exe",
                        exe_path=rf"C:\Program Files\{app.name}\{app.name}.exe",
                    )
                )
                services.append(
                    core.WindowsService(
                        name=f"{app.name}Service",
                        display_name=f"{app.name} Service",
                        binary_path=rf"C:\Program Files\{app.name}\service.exe",
                        state="running",
                        start_mode="自動",
                        pid=4100 + index,
                    )
                )
        else:
            self.set_status("実行中のサービスとプロセスを確認しています…")
            QApplication.processEvents()
            services = []
            processes = []
            for app in apps:
                services.extend(core.find_app_services(app))
                processes.extend(core.find_app_processes(app))
            services = core.dedupe_services(services)
            processes = core.dedupe_processes(processes)
            for service in services:
                core.query_service_state(service)
            self.apply_filter()
        if not processes and not services:
            return True

        label = (
            f"「{apps[0].name}」" if len(apps) == 1 else f"{len(apps)}件のアプリ"
        )
        dialog = RuntimeStopDialog(
            apps[0], processes, services, parent=self, title_label=label
        )
        if dialog.exec() != QDialog.Accepted:
            return False

        if self.demo:
            QMessageBox.information(
                self,
                "デモモード",
                f"サービス {len(services)} 件とプロセス {len(processes)} 件を"
                "止めたことにして続けます（デモのため実際には止めていません）。",
            )
            return True

        failures: list[str] = []
        stopped_services = 0
        if services:
            backup_dir = os.path.join(
                os.path.expanduser("~"),
                "Documents",
                "MabuUninstaller",
                "backups",
            )
            done, service_failures = core.stop_and_delete_services(
                services, backup_dir=backup_dir
            )
            stopped_services = len(done)
            failures.extend(service_failures)
            if service_failures and not is_admin():
                failures.append(
                    "管理者で再起動すると止められる場合があります"
                    "（ファイル > 管理者で再起動）"
                )
            # 🧹 サービス停止でプロセスも終わることがあるため取り直す
            time.sleep(0.5)
            processes = core.dedupe_processes(
                [
                    process
                    for app in apps
                    for process in core.find_app_processes(app)
                ]
            )

        killed: list[core.RunningProcess] = []
        if processes:
            killed, process_failures = core.kill_processes(processes)
            failures.extend(process_failures)
            time.sleep(0.5)

        self._record_history(
            "サービス・プロセス停止",
            apps[0].name if len(apps) == 1 else f"{len(apps)}件のアプリ",
            f"サービス{stopped_services}件、プロセス{len(killed)}件"
            + (f"、問題{len(failures)}件" if failures else ""),
            "成功" if not failures else "一部失敗",
        )
        if failures:
            answer = QMessageBox.question(
                self,
                "サービスとプロセスの停止",
                f"サービス {stopped_services} 件、プロセス {len(killed)} 件を"
                "止めましたが、問題が残っています。\n"
                + "\n".join(failures)
                + "\n\nこのまま残骸スキャンを続けますか？"
                "（使用中のファイルは削除できない場合があります）",
            )
            return answer == QMessageBox.Yes
        self.set_status(
            f"サービス {stopped_services} 件、プロセス {len(killed)} 件を"
            "止めました"
        )
        return True


    def _open_leftover_dialog(
        self, app: InstalledApp, stop_processes: bool = False
    ) -> None:
        if stop_processes and not self._stop_app_runtime(app):
            return
        if self.demo:
            items = [
                LeftoverItem(
                    kind="folder",
                    path=rf"C:\Users\user\AppData\Roaming\{app.name}",
                    reason="AppData (Roaming) にアプリ名と一致するフォルダ",
                    confidence="high",
                    size_bytes=12 * 1024 * 1024,
                    checked=True,
                ),
                LeftoverItem(
                    kind="shortcut",
                    path=rf"C:\Users\user\Desktop\{app.name}.lnk",
                    reason="アプリ名のショートカット",
                    confidence="high",
                    checked=True,
                ),
                LeftoverItem(
                    kind="registry",
                    path=rf"HKCU\SOFTWARE\{app.publisher}\{app.name}",
                    reason="発行元配下の設定キー",
                    confidence="medium",
                    registry_hive="HKCU",
                ),
                LeftoverItem(
                    kind="startup",
                    path=(
                        r"HKCU\SOFTWARE\Microsoft\Windows\CurrentVersion\Run"
                        f"  [{app.name}]"
                    ),
                    reason=rf"スタートアップ登録: C:\Program Files\{app.name}\{app.name}.exe",
                    confidence="high",
                    checked=True,
                    registry_hive="HKCU",
                    registry_key=(
                        r"SOFTWARE\Microsoft\Windows\CurrentVersion\Run"
                    ),
                    registry_value_name=app.name,
                ),
                LeftoverItem(
                    kind="task",
                    path=rf"\{app.name}Update",
                    reason=rf"タスクスケジューラ: C:\Program Files\{app.name}\updater.exe",
                    confidence="high",
                    checked=True,
                    task_name=f"{app.name}Update",
                    task_path="\\",
                ),
            ]
        else:
            self.set_status("残骸をスキャンしています…")
            QApplication.processEvents()
            items = core.scan_leftovers(app)
            self.apply_filter()
        if not items:
            QMessageBox.information(
                self,
                "残骸スキャン",
                "残骸らしいものは見つかりませんでした。きれいに消えています。",
            )
            return
        dialog = LeftoverDialog(
            app,
            items,
            demo=self.demo,
            parent=self,
            history_recorder=self._record_history,
        )
        dialog.changed.connect(self.reload)
        dialog.exec()

    # 📌 その他の操作

    def open_folder(self) -> None:
        app = self.selected_app()
        if app is None:
            return
        target = app.install_location
        if not target or not os.path.isdir(target):
            exe_path = core.guess_exe_path(app)
            target = os.path.dirname(exe_path) if exe_path else ""
        if target and os.path.isdir(target):
            try:
                os.startfile(target)  # noqa: S606 - Windows のフォルダを開く
            except OSError as exc:
                QMessageBox.information(
                    self,
                    "フォルダを開けません",
                    f"権限のため開けない場合があります。\n{target}\n{exc}",
                )
        else:
            QMessageBox.information(
                self, "フォルダが見つかりません",
                "インストール先フォルダが見つかりませんでした。",
            )

    def open_registry(self) -> None:
        app = self.selected_app()
        if app is None or not app.registry_path:
            return
        if sys.platform != "win32":
            QMessageBox.information(
                self, "レジストリ", f"レジストリキー:\n{app.registry_path}"
            )
            return
        try:
            import winreg

            applets = r"Software\Microsoft\Windows\CurrentVersion\Applets\Regedit"
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, applets) as key:
                winreg.SetValueEx(
                    key, "LastKey", 0, winreg.REG_SZ,
                    "コンピューター\\" + app.registry_path,
                )
            subprocess.Popen(["regedit.exe"])
        except Exception as exc:
            QMessageBox.warning(self, "レジストリ", f"開けませんでした。\n{exc}")

    def open_website(self) -> None:
        app = self.selected_app()
        if app is None:
            return
        url = app.url_info_about or app.help_link
        if url:
            QDesktopServices.openUrl(QUrl(url))

    def export_list(self) -> None:
        path, selected_filter = QFileDialog.getSaveFileName(
            self,
            "一覧を書き出す",
            "installed-apps.csv",
            "CSV (*.csv);;JSON (*.json);;HTML (*.html);;テキスト (*.txt)",
        )
        if not path:
            return
        extension = os.path.splitext(path)[1].lower()
        if extension == ".json":
            fmt = "json"
        elif extension == ".html":
            fmt = "html"
        elif extension == ".txt":
            fmt = "txt"
        else:
            fmt = "csv"
            if not extension:
                path += ".csv"
        content = core.export_apps(self.filtered, fmt)
        encoding = "utf-8-sig" if fmt in ("csv", "txt") else "utf-8"
        try:
            with open(path, "w", encoding=encoding, newline="") as handle:
                handle.write(content)
        except OSError as exc:
            QMessageBox.warning(self, "書き出し", f"保存できませんでした。\n{exc}")
            return
        self.set_status(f"書き出しました: {path}")

    def _restart_as_admin(self) -> None:
        if restart_as_admin():
            self.close()
        else:
            QMessageBox.information(
                self, "管理者で再起動", "管理者権限での起動がキャンセルされました。"
            )

    # 📌 エクスプローラーの右クリックメニュー連携

    def _launcher_command(self) -> list[str]:
        """右クリックメニューから自分を起動するためのコマンド。"""
        if getattr(sys, "frozen", False):
            return [sys.executable]
        python = sys.executable
        pythonw = os.path.join(os.path.dirname(python), "pythonw.exe")
        if os.path.exists(pythonw):
            python = pythonw
        script = os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "main.py"
        )
        return [python, script]

    def _toggle_context_menu(self, checked: bool) -> None:
        try:
            if checked:
                core.register_context_menu(
                    self._launcher_command(),
                    icon_path=app_icon_path(),
                )
                QMessageBox.information(
                    self,
                    "右クリックメニュー",
                    "エクスプローラーで exe・ショートカット・フォルダを"
                    "右クリックすると「Mabu Uninstallerで削除」と"
                    "「Mabu Uninstallerで強制削除（残骸スキャン）」が"
                    "出るようになりました。\n"
                    "Windows 11 では「その他のオプションを表示」の中に出ます。",
                )
            else:
                core.unregister_context_menu()
                self.set_status("右クリックメニューの登録を外しました")
        except Exception as exc:
            QMessageBox.warning(
                self, "右クリックメニュー", f"変更できませんでした。\n{exc}"
            )
            self.context_menu_action.blockSignals(True)
            self.context_menu_action.setChecked(
                core.is_context_menu_registered()
            )
            self.context_menu_action.blockSignals(False)

    def _handle_pending_path(self) -> None:
        """右クリックメニューから渡されたパスに対応するアプリを開く。"""
        path = self.pending_path
        action = self.pending_action
        self.pending_path = ""
        self.pending_action = ""
        if not path:
            return
        target = path
        if path.lower().endswith(".lnk"):
            resolved = core.extract_lnk_target(path)
            if resolved:
                target = resolved
        app = core.find_app_for_path(self.apps, target)
        if app is None and self.demo:
            app = self.apps[0] if self.apps else None
        if app is not None:
            self._select_app(app)
            if action == "force":
                self.scan_selected_leftovers()
            else:
                self.uninstall_selected()
            return
        answer = QMessageBox.question(
            self,
            "アプリが見つかりません",
            f"「{path}」に対応するインストール済みアプリが"
            "見つかりませんでした。\n"
            "この場所を対象に残骸スキャンだけ実行しますか？",
        )
        if answer == QMessageBox.Yes:
            synthetic = core.synthetic_app_for_path(target)
            if self._restore_point_default():
                if not self._maybe_create_restore_point(synthetic):
                    return
            if self._stop_app_runtime(synthetic):
                self._open_leftover_dialog(synthetic)

    def _select_app(self, app: InstalledApp) -> None:
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 0)
            if item is not None and item.data(Qt.UserRole) is app:
                self.table.selectRow(row)
                self.table.scrollToItem(item)
                self.table.setFocus()
                return


    def _record_history(
        self,
        action: str,
        app_name: str,
        detail: str = "",
        result: str = "",
    ) -> None:
        if self.demo:
            return
        try:
            core.append_history(action, app_name, detail, result)
        except OSError:
            pass

    def show_history(self) -> None:
        entries = (
            core.demo_history() if self.demo else core.load_history()
        )
        dialog = HistoryDialog(entries, demo=self.demo, parent=self)
        dialog.exec()

    def show_usage(self) -> None:
        QMessageBox.information(
            self,
            "使い方",
            "1. 一覧からプログラムを選んで、ダブルクリック、Enterキー、"
            "または右クリック > アンインストールで削除します。\n"
            "2. 終了後に「残骸が見つかりました」が開き、残ったフォルダ・"
            "ショートカット・設定キーの候補が出ます。\n"
            "3. チェックしたものだけ削除します。ファイルはゴミ箱へ送られ、"
            "レジストリはバックアップ後に削除されます。\n\n"
            "・一覧でそのまま文字を打つと検索できます（下部の検索欄でも可）。\n"
            "・最近入れたプログラムはオレンジ色で表示されます。\n"
            "・再読み込みは F5、配色は「表示 > 配色」で切り替えられます。\n"
            "・強制削除では、Windowsサービスと実行中のプロセスを確認して"
            "止めてから"
            "残骸を探します。\n"
            "・消えたのに一覧に残るものは、右クリック > 一覧からエントリを"
            "削除で消せます。\n"
            "・Program Files 配下など権限が要る場所は「ファイル > 管理者で"
            "再起動」から起動し直すと消せる場合があります。\n"
            "・Microsoft Storeアプリは「表示 > Microsoft Storeアプリ」"
            "（Ctrl+Tab）で切り替えて表示・削除できます。",
        )

    def show_about(self) -> None:
        QMessageBox.information(
            self,
            "バージョン情報",
            f"{core.APP_NAME} {core.APP_VERSION}\n"
            "インストール済みアプリの削除と残骸の片付けを行う自作ツールです。",
        )

    def closeEvent(self, event) -> None:
        self.settings.setValue("geometry", self.saveGeometry())
        super().closeEvent(event)


# 🚀 起動


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    demo = "--demo" in args
    screenshot_path = ""
    if "--screenshot" in args:
        index = args.index("--screenshot")
        if index + 1 < len(args):
            screenshot_path = args[index + 1]
            demo = True
    pending_path = ""
    pending_action = ""
    for flag, action_name in (
        ("--uninstall-path", "uninstall"),
        ("--force-path", "force"),
    ):
        if flag in args:
            index = args.index(flag)
            if index + 1 < len(args):
                pending_path = args[index + 1]
                pending_action = action_name

    # 💡 GUIを開かない一覧書き出し（削除は行わない）
    if "--export-list" in args:
        index = args.index("--export-list")
        if index + 1 >= len(args):
            print("--export-list には保存先パスが必要です", file=sys.stderr)
            return 2
        export_path = args[index + 1]
        fmt = os.path.splitext(export_path)[1].lower().lstrip(".") or "csv"
        if "--format" in args:
            fmt_index = args.index("--format")
            if fmt_index + 1 >= len(args):
                print("--format には形式が必要です", file=sys.stderr)
                return 2
            fmt = args[fmt_index + 1].lower()
        if fmt not in ("csv", "json", "html", "txt"):
            print(f"未対応の形式です: {fmt}", file=sys.stderr)
            return 2
        try:
            if demo:
                apps = (
                    core.demo_store_apps()
                    if "--store" in args
                    else core.demo_apps()
                )
            elif "--store" in args:
                apps = core.load_store_apps(
                    include_system="--include-system" in args
                )
            else:
                apps = core.load_installed_apps(
                    include_system="--include-system" in args,
                    include_updates="--include-updates" in args,
                )
            encoding = "utf-8-sig" if fmt in ("csv", "txt") else "utf-8"
            with open(export_path, "w", encoding=encoding, newline="") as handle:
                handle.write(core.export_apps(apps, fmt))
        except OSError as exc:
            print(f"書き出せませんでした: {exc}", file=sys.stderr)
            return 1
        print(f"{len(apps)} 件を書き出しました: {export_path}")
        return 0

    app = QApplication(sys.argv)
    app.setApplicationName(core.APP_NAME)
    app.setWindowIcon(load_app_icon())
    app.setStyleSheet(STYLE)
    window = MainWindow(
        demo=demo,
        pending_path=pending_path,
        pending_action=pending_action,
    )
    window.show()

    if screenshot_path:
        # 🧪 画面確認用: 1行目を選んで撮って終了する
        if window.table.rowCount():
            window.table.selectRow(0)
        app.processEvents()
        QTimer.singleShot(
            400,
            lambda: (window.grab().save(screenshot_path), app.quit()),
        )
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
