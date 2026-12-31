# 🧪 確認ダイアログ群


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



