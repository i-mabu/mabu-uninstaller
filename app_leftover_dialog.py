# 📝 履歴と残骸スキャン結果ダイアログ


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

from app_helpers import is_admin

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


