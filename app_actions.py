# 🚀 メインウィンドウの操作（削除・アンインストール・残骸）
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

from app_helpers import is_admin
from app_workers import BatchUninstallWorker, RestorePointWorker, UninstallWorker
from app_dialogs import BatchConfirmDialog, RuntimeStopDialog, UninstallConfirmDialog
from app_leftover_dialog import LeftoverDialog


class UninstallActionsMixin:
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

