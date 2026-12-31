# 📝 削除履歴と一覧の書き出し
# 💡 core.py（ファサード）から再公開される。画面には依存しない

from __future__ import annotations

import csv
import html
import io
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

try:
    import winreg
except ImportError:  # Windows 以外ではデモ表示のみ
    winreg = None  # type: ignore[assignment]

from core_common import (
    InstalledApp,
    format_size,
    prepare_uninstall_command,
)

# 📝 削除履歴


@dataclass
class HistoryEntry:
    """削除履歴1件。"""

    timestamp: str  # ISO 8601（ローカル時刻）
    action: str
    app_name: str
    detail: str = ""
    result: str = ""  # 成功 / 失敗 / 未完了 / 中止 など

    @property
    def display_time(self) -> str:
        return self.timestamp.replace("T", " ")[:19]


def default_history_path(home: str | None = None) -> str:
    base = home or os.path.expanduser("~")
    return os.path.join(
        base, "Documents", "MabuUninstaller", "history.jsonl"
    )


def append_history(
    action: str,
    app_name: str,
    detail: str = "",
    result: str = "",
    path: str | None = None,
    now: datetime | None = None,
) -> HistoryEntry:
    """履歴を1件追記する（JSONL形式）。"""
    import json

    entry = HistoryEntry(
        timestamp=(now or datetime.now()).isoformat(timespec="seconds"),
        action=action,
        app_name=app_name,
        detail=detail,
        result=result,
    )
    target = path or default_history_path()
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "a", encoding="utf-8") as handle:
        handle.write(
            json.dumps(
                {
                    "timestamp": entry.timestamp,
                    "action": entry.action,
                    "app_name": entry.app_name,
                    "detail": entry.detail,
                    "result": entry.result,
                },
                ensure_ascii=False,
            )
            + "\n"
        )
    return entry


def load_history(
    path: str | None = None,
    limit: int = 1000,
) -> list[HistoryEntry]:
    """履歴を新しい順に読み込む。壊れた行は飛ばす。"""
    import json

    target = path or default_history_path()
    if not os.path.exists(target):
        return []
    entries: list[HistoryEntry] = []
    with open(target, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                data = json.loads(line)
            except ValueError:
                continue
            if not isinstance(data, dict):
                continue
            entries.append(
                HistoryEntry(
                    timestamp=str(data.get("timestamp", "")),
                    action=str(data.get("action", "")),
                    app_name=str(data.get("app_name", "")),
                    detail=str(data.get("detail", "")),
                    result=str(data.get("result", "")),
                )
            )
    entries.reverse()
    return entries[:limit] if limit > 0 else entries


def clear_history(path: str | None = None) -> None:
    target = path or default_history_path()
    if os.path.exists(target):
        os.remove(target)


def history_to_csv(entries: list[HistoryEntry]) -> str:
    import csv
    import io

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["日時", "操作", "アプリ", "詳細", "結果"])
    for entry in entries:
        writer.writerow(
            [
                entry.display_time,
                entry.action,
                entry.app_name,
                entry.detail,
                entry.result,
            ]
        )
    return buffer.getvalue()


def demo_history() -> list[HistoryEntry]:
    return [
        HistoryEntry(
            "2026-12-16T12:05:00",
            "アンインストール",
            "MabuSnip",
            "バージョン 0.2.0 / 18.0 MB",
            "成功",
        ),
        HistoryEntry(
            "2026-12-16T12:05:20",
            "残骸削除",
            "MabuSnip",
            "フォルダ1件、スタートアップ1件、タスク1件（合計 12.0 MB）",
            "成功",
        ),
        HistoryEntry(
            "2026-12-16T11:58:00",
            "復元ポイント",
            "一括削除（3件）",
            "Mabu Uninstaller: 一括削除（3件） の削除前",
            "成功",
        ),
        HistoryEntry(
            "2026-12-16T11:59:10",
            "一括アンインストール",
            "Discord",
            "バージョン 1.0.9 / 500.0 MB",
            "成功",
        ),
        HistoryEntry(
            "2026-12-15T21:40:00",
            "サービス・プロセス停止",
            "SampleApp",
            "サービス1件、プロセス2件",
            "成功",
        ),
        HistoryEntry(
            "2026-12-15T21:41:00",
            "エントリ削除",
            "OldApp",
            "一覧エントリのみ削除（.regバックアップ付き）",
            "成功",
        ),
    ]



# 📌 一覧の書き出し


def export_apps(apps: list[InstalledApp], fmt: str) -> str:
    # 💡 JSON形式は再インストール前の棚卸しや他ツール連携用
    if fmt == "json":
        records = [
            {
                "name": app.name,
                "publisher": app.publisher,
                "version": app.version,
                "size_bytes": app.size_bytes,
                "install_date": app.install_date,
                "install_location": app.install_location,
                "uninstall_command": prepare_uninstall_command(app),
                "quiet_uninstall_command": prepare_uninstall_command(
                    app, quiet=True
                ),
                "is_store": app.is_store,
                "package_full_name": app.package_full_name,
                "registry_path": app.registry_path,
            }
            for app in apps
        ]
        return json.dumps(
            {"count": len(records), "apps": records},
            ensure_ascii=False,
            indent=2,
        ) + "\n"
    if fmt == "csv":
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(
            ["アプリ名", "発行元", "バージョン", "サイズ", "インストール日",
             "インストール先", "アンインストールコマンド"]
        )
        for app in apps:
            writer.writerow(
                [app.name, app.publisher, app.version,
                 format_size(app.size_bytes), app.install_date,
                 app.install_location, app.uninstall_string]
            )
        return buffer.getvalue()
    if fmt == "html":
        rows = []
        for app in apps:
            rows.append(
                "<tr>"
                f"<td>{html.escape(app.name)}</td>"
                f"<td>{html.escape(app.publisher)}</td>"
                f"<td>{html.escape(app.version)}</td>"
                f"<td>{html.escape(format_size(app.size_bytes))}</td>"
                f"<td>{html.escape(app.install_date)}</td>"
                f"<td>{html.escape(app.install_location)}</td>"
                "</tr>"
            )
        return (
            "<!DOCTYPE html>\n<html lang=\"ja\"><head><meta charset=\"utf-8\">"
            f"<title>インストール済みアプリ一覧</title></head><body>"
            f"<h1>インストール済みアプリ一覧（{len(apps)} 件）</h1>"
            "<table border=\"1\" cellspacing=\"0\" cellpadding=\"6\">"
            "<tr><th>アプリ名</th><th>発行元</th><th>バージョン</th>"
            "<th>サイズ</th><th>インストール日</th><th>インストール先</th></tr>"
            + "".join(rows)
            + "</table></body></html>\n"
        )
    # 💡 テキスト形式
    lines = [f"インストール済みアプリ一覧（{len(apps)} 件）", ""]
    for app in apps:
        lines.append(
            f"{app.name}  {app.version}  {app.publisher}  "
            f"{format_size(app.size_bytes)}  {app.install_date}"
        )
    return "\n".join(lines) + "\n"


