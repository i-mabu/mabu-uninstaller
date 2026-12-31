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

from app_theme import (
    DARK_STYLE,
    LIGHT_STYLE,
    STYLE,
)
from app_helpers import (
    SortableItem,
    app_icon_path,
    is_admin,
    load_app_icon,
    restart_as_admin,
)
from app_workers import (
    BatchUninstallWorker,
    RestorePointWorker,
    StoreLoadWorker,
    UninstallWorker,
)
from app_dialogs import (
    BatchConfirmDialog,
    RuntimeStopDialog,
    UninstallConfirmDialog,
)
from app_leftover_dialog import (
    HistoryDialog,
    LeftoverDialog,
)
from app_actions import UninstallActionsMixin
from app_misc_actions import MiscActionsMixin

# 📌 メインウィンドウ


class MainWindow(QMainWindow, UninstallActionsMixin, MiscActionsMixin):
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
