# 🔧 Mabu Uninstaller の中核処理
# レジストリ読み取り・残骸スキャン・書き出しなど、画面に依存しない部分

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

APP_NAME = "Mabu Uninstaller"
APP_VERSION = "0.13.0"

UNINSTALL_KEY = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"

# 🧩 データ型


@dataclass
class InstalledApp:
    """インストール済みアプリ1件分の情報。"""

    name: str
    publisher: str = ""
    version: str = ""
    size_kb: int = 0
    install_date: str = ""  # YYYY-MM-DD
    install_location: str = ""
    uninstall_string: str = ""
    quiet_uninstall_string: str = ""
    display_icon: str = ""
    url_info_about: str = ""
    help_link: str = ""
    registry_hive: str = ""  # HKLM / HKCU
    registry_key: str = ""  # サブキー名
    registry_view: int = 64  # 64 / 32
    system_component: bool = False
    windows_installer: bool = False
    no_remove: bool = False
    # 💡 Microsoft Store アプリ（Appx / MSIX）用
    is_store: bool = False
    package_full_name: str = ""
    package_family_name: str = ""

    @property
    def registry_path(self) -> str:
        if not self.registry_hive:
            return ""
        return f"{self.registry_hive}\\{UNINSTALL_KEY}\\{self.registry_key}"

    @property
    def size_bytes(self) -> int:
        return max(0, self.size_kb) * 1024

    def dedupe_key(self) -> tuple[str, str, str]:
        return (
            self.name.strip().lower(),
            self.version.strip().lower(),
            self.uninstall_string.strip().lower(),
        )


@dataclass
class LeftoverItem:
    """残骸スキャンで見つかった候補1件。"""

    kind: str  # folder / file / shortcut / registry / startup / task
    path: str
    reason: str
    confidence: str  # high / medium
    size_bytes: int = 0
    registry_hive: str = ""
    registry_view: int = 64
    checked: bool = False
    # 💡 スタートアップ（Runキー）用
    registry_key: str = ""
    registry_value_name: str = ""
    # 💡 タスクスケジューラ用
    task_name: str = ""
    task_path: str = ""

    @property
    def kind_label(self) -> str:
        return {
            "folder": "フォルダ",
            "file": "ファイル",
            "shortcut": "ショートカット",
            "registry": "レジストリ",
            "startup": "スタートアップ",
            "task": "タスク",
        }.get(self.kind, self.kind)

    @property
    def confidence_label(self) -> str:
        return "高" if self.confidence == "high" else "中"


# 🎨 表示用フォーマット


def format_size(size_bytes: int) -> str:
    if size_bytes <= 0:
        return "-"
    units = ["B", "KB", "MB", "GB", "TB"]
    value = float(size_bytes)
    for unit in units:
        if value < 1024 or unit == units[-1]:
            if unit in ("B", "KB"):
                return f"{value:.0f} {unit}"
            return f"{value:.1f} {unit}"
        value /= 1024
    return "-"


def parse_install_date(raw: object) -> str:
    """レジストリの InstallDate（YYYYMMDD など）を YYYY-MM-DD にそろえる。"""
    text = str(raw or "").strip()
    for fmt in ("%Y%m%d", "%Y-%m-%d", "%Y/%m/%d"):
        try:
            return datetime.strptime(text[:10], fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return ""


# 🤖 アンインストールコマンドの整形


def clean_path_value(raw: object) -> str:
    """引用符やアイコン番号（,0）を落としてパスらしい文字列にする。"""
    text = os.path.expandvars(str(raw or "").strip())
    if text.startswith('"'):
        end = text.find('"', 1)
        if end > 0:
            text = text[1:end]
    text = re.sub(r",-?\d+$", "", text).strip().strip('"')
    return text


def prepare_uninstall_command(app: InstalledApp, quiet: bool = False) -> str:
    """実行するアンインストールコマンド文字列を返す。

    MSI の /I（修復・変更）は /X（削除）へ置き換える。
    サイレント指定時は QuietUninstallString を優先し、MSI なら /qn を足す。
    Store アプリは Remove-AppxPackage を PowerShell で実行する。
    """
    if app.is_store:
        full_name = app.package_full_name.strip()
        # 🤖 パッケージ名として妥当な文字だけを許可する（コマンド注入防止）
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._~-]*", full_name):
            return ""
        return (
            "powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "
            f"\"Remove-AppxPackage -Package '{full_name}'\""
        )
    command = ""
    if quiet and app.quiet_uninstall_string.strip():
        command = app.quiet_uninstall_string.strip()
    else:
        command = app.uninstall_string.strip()
    if not command:
        return ""
    command = os.path.expandvars(command)

    if re.search(r"msiexec", command, re.IGNORECASE):
        command = re.sub(r"/I(?=\s*\{)", "/X", command, flags=re.IGNORECASE)
        command = re.sub(r"/I(?=\s)", "/X ", command, flags=re.IGNORECASE)
        if quiet and not re.search(r"/q", command, re.IGNORECASE):
            command = command + " /qn /norestart"
    return command


def guess_exe_path(app: InstalledApp) -> str:
    """アイコン取得やフォルダ表示に使う実行ファイルのパスを推定する。"""
    icon = clean_path_value(app.display_icon)
    if icon.lower().endswith((".exe", ".dll", ".ico")) and os.path.exists(icon):
        return icon
    command = app.uninstall_string.strip()
    match = re.search(r'"([^"]+\.exe)"', command, re.IGNORECASE)
    if match and os.path.exists(match.group(1)):
        return match.group(1)
    match = re.search(r"([A-Za-z]:\\[^\"]+?\.exe)", command, re.IGNORECASE)
    if match and os.path.exists(match.group(1)):
        return match.group(1)
    if app.install_location and os.path.isdir(app.install_location):
        try:
            for entry in sorted(os.listdir(app.install_location)):
                if entry.lower().endswith(".exe") and "unins" not in entry.lower():
                    return os.path.join(app.install_location, entry)
        except OSError:
            pass
    return icon


# 📌 名前の正規化と保護判定（各モジュール共通）

_GENERIC_TOKENS = {
    "the", "for", "and", "windows", "microsoft", "software", "app",
    "application", "setup", "installer", "uninstall", "version",
    "edition", "free", "pro", "x64", "x86", "64bit", "32bit",
}


def normalize_name(text: str) -> str:
    """比較用に名前をそろえる（小文字化・記号とバージョン番号の除去）。"""
    lowered = text.lower()
    lowered = re.sub(r"\b\d+(\.\d+)+\b", " ", lowered)
    lowered = re.sub(r"[^0-9a-zぁ-んァ-ヶ一-龠]+", " ", lowered)
    tokens = [t for t in lowered.split() if t and not t.isdigit()]
    return " ".join(tokens)


def distinctive_tokens(text: str) -> list[str]:
    return [
        token
        for token in normalize_name(text).split()
        if len(token) >= 4 and token not in _GENERIC_TOKENS
    ]


def _names_match(folder_name: str, app: InstalledApp) -> str | None:
    """フォルダ名とアプリ名の一致度を返す（high / medium / None）。"""
    folder_norm = normalize_name(folder_name)
    app_norm = normalize_name(app.name)
    if not folder_norm or not app_norm:
        return None
    if folder_norm == app_norm:
        return "high"
    folder_tokens = set(folder_norm.split())
    app_tokens = set(app_norm.split())
    distinctive = set(distinctive_tokens(app.name))
    if distinctive and distinctive.issubset(folder_tokens):
        return "medium"
    if folder_tokens and folder_tokens.issubset(app_tokens) and len(
        folder_norm.replace(" ", "")
    ) >= 5:
        return "medium"
    compact_folder = folder_norm.replace(" ", "")
    compact_app = app_norm.replace(" ", "")
    if len(compact_folder) >= 5 and (
        compact_folder in compact_app or compact_app in compact_folder
    ):
        return "medium"
    return None


def protected_paths(env: dict[str, str] | None = None) -> set[str]:
    """絶対に削除候補へ出さない場所の一覧。"""
    source = env if env is not None else os.environ
    candidates = [
        source.get("SystemRoot", r"C:\Windows"),
        source.get("ProgramFiles", r"C:\Program Files"),
        source.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
        source.get("ProgramData", r"C:\ProgramData"),
        source.get("USERPROFILE", ""),
        source.get("APPDATA", ""),
        source.get("LOCALAPPDATA", ""),
        source.get("PUBLIC", r"C:\Users\Public"),
        r"C:\Users",
        "C:\\",
    ]
    result = set()
    for path in candidates:
        if path:
            result.add(os.path.normcase(os.path.normpath(path)))
    return result


def is_protected(path: str, env: dict[str, str] | None = None) -> bool:
    normalized = os.path.normcase(os.path.normpath(path))
    if normalized in protected_paths(env):
        return True
    # 💡 ドライブ直下は常に保護する
    if re.fullmatch(r"[a-z]:\\?", normalized):
        return True
    # 💡 Windows フォルダ配下は候補にしない
    system_root = os.path.normcase(
        os.path.normpath((env or os.environ).get("SystemRoot", r"C:\Windows"))
    )
    if normalized == system_root or normalized.startswith(system_root + "\\"):
        return True
    return False
# 📌 レジストリのバックアップ（各モジュール共通）


def backup_registry_key(hive: str, subkey: str, view: int, backup_dir: str) -> str:
    """削除前に reg export で .reg バックアップを作り、そのパスを返す。"""
    os.makedirs(backup_dir, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    safe_name = re.sub(r"[^0-9A-Za-zぁ-んァ-ヶ一-龠._-]+", "_", subkey)[-80:]
    backup_path = os.path.join(backup_dir, f"{stamp}-{hive}-{safe_name}.reg")
    command = ["reg", "export", f"{hive}\\{subkey}", backup_path, "/y"]
    if view == 32:
        command.append("/reg:32")
    completed = subprocess.run(
        command, capture_output=True, text=True, timeout=30
    )
    if completed.returncode != 0:
        raise OSError(completed.stderr.strip() or "reg export に失敗しました")
    return backup_path
# 📌 パスの正規化（各モジュール共通）


def _norm_path(path: str) -> str:
    if not path:
        return ""
    normalized = path.replace("/", "\\").strip().rstrip("\\")
    return normalized.lower()
