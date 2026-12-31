# 📌 メインウィンドウのその他の操作
# 💡 MainWindow が多重継承で取り込む。単体では画面にならない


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

from app_helpers import app_icon_path, restart_as_admin
from app_leftover_dialog import HistoryDialog


class MiscActionsMixin:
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

