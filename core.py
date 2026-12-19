# ------------------
# Mabu Uninstaller の中核処理
# レジストリ読み取り・残骸スキャン・書き出しなど、画面に依存しない部分
# ------------------

from __future__ import annotations

import csv
import html
import io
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
APP_VERSION = "0.12.0"

UNINSTALL_KEY = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"

# ------------------
# データ型
# ------------------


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
    # Microsoft Store アプリ（Appx / MSIX）用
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
    # スタートアップ（Runキー）用
    registry_key: str = ""
    registry_value_name: str = ""
    # タスクスケジューラ用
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


# ------------------
# 表示用フォーマット
# ------------------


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


# ------------------
# アンインストールコマンドの整形
# ------------------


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
        # パッケージ名として妥当な文字だけを許可する（コマンド注入防止）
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


# ------------------
# レジストリからの一覧取得
# ------------------


def app_from_values(
    values: dict[str, object],
    hive: str,
    key_name: str,
    view: int,
) -> InstalledApp | None:
    name = str(values.get("DisplayName") or "").strip()
    if not name:
        return None
    try:
        size_kb = int(values.get("EstimatedSize") or 0)
    except (TypeError, ValueError):
        size_kb = 0
    return InstalledApp(
        name=name,
        publisher=str(values.get("Publisher") or "").strip(),
        version=str(values.get("DisplayVersion") or "").strip(),
        size_kb=size_kb,
        install_date=parse_install_date(values.get("InstallDate")),
        install_location=clean_path_value(values.get("InstallLocation")),
        uninstall_string=str(values.get("UninstallString") or "").strip(),
        quiet_uninstall_string=str(
            values.get("QuietUninstallString") or ""
        ).strip(),
        display_icon=str(values.get("DisplayIcon") or "").strip(),
        url_info_about=str(values.get("URLInfoAbout") or "").strip(),
        help_link=str(values.get("HelpLink") or "").strip(),
        registry_hive=hive,
        registry_key=key_name,
        registry_view=view,
        system_component=bool(values.get("SystemComponent")),
        windows_installer=bool(values.get("WindowsInstaller")),
        no_remove=bool(values.get("NoRemove")),
    )


def _is_update_entry(values: dict[str, object]) -> bool:
    release_type = str(values.get("ReleaseType") or "").lower()
    if release_type in ("update", "hotfix", "security update"):
        return True
    if values.get("ParentKeyName"):
        return True
    return False


def load_installed_apps(
    include_system: bool = False,
    include_updates: bool = False,
) -> list[InstalledApp]:
    """HKLM / HKCU の 64bit・32bit 両ビューからアプリ一覧を読む。"""
    if winreg is None:
        return []

    sources = [
        (winreg.HKEY_LOCAL_MACHINE, "HKLM", 64, winreg.KEY_WOW64_64KEY),
        (winreg.HKEY_LOCAL_MACHINE, "HKLM", 32, winreg.KEY_WOW64_32KEY),
        (winreg.HKEY_CURRENT_USER, "HKCU", 64, winreg.KEY_WOW64_64KEY),
        (winreg.HKEY_CURRENT_USER, "HKCU", 32, winreg.KEY_WOW64_32KEY),
    ]
    found: dict[tuple[str, str, str], InstalledApp] = {}

    for hive_handle, hive_name, view, view_flag in sources:
        try:
            root = winreg.OpenKey(
                hive_handle, UNINSTALL_KEY, 0, winreg.KEY_READ | view_flag
            )
        except OSError:
            continue
        with root:
            index = 0
            while True:
                try:
                    key_name = winreg.EnumKey(root, index)
                except OSError:
                    break
                index += 1
                try:
                    sub = winreg.OpenKey(
                        root, key_name, 0, winreg.KEY_READ | view_flag
                    )
                except OSError:
                    continue
                values: dict[str, object] = {}
                with sub:
                    value_index = 0
                    while True:
                        try:
                            value_name, value_data, _ = winreg.EnumValue(
                                sub, value_index
                            )
                        except OSError:
                            break
                        value_index += 1
                        values[value_name] = value_data
                if not include_updates and _is_update_entry(values):
                    continue
                app = app_from_values(values, hive_name, key_name, view)
                if app is None:
                    continue
                if app.system_component and not include_system:
                    continue
                key = app.dedupe_key()
                existing = found.get(key)
                if existing is None or _info_score(app) > _info_score(existing):
                    found[key] = app

    return sorted(found.values(), key=lambda a: a.name.lower())


def _info_score(app: InstalledApp) -> int:
    score = 0
    for value in (
        app.publisher,
        app.version,
        app.install_location,
        app.uninstall_string,
        app.display_icon,
        app.install_date,
    ):
        if value:
            score += 1
    if app.size_kb:
        score += 1
    if app.registry_view == 64:
        score += 1
    return score


# ------------------
# 残骸スキャン
# ------------------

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
    # ドライブ直下は常に保護する
    if re.fullmatch(r"[a-z]:\\?", normalized):
        return True
    # Windows フォルダ配下は候補にしない
    system_root = os.path.normcase(
        os.path.normpath((env or os.environ).get("SystemRoot", r"C:\Windows"))
    )
    if normalized == system_root or normalized.startswith(system_root + "\\"):
        return True
    return False


def folder_size(path: str, limit: int = 20000) -> int:
    total = 0
    count = 0
    for dirpath, _dirnames, filenames in os.walk(path):
        for filename in filenames:
            count += 1
            if count > limit:
                return total
            try:
                total += os.path.getsize(os.path.join(dirpath, filename))
            except OSError:
                continue
    return total


def default_scan_roots(env: dict[str, str] | None = None) -> dict[str, str]:
    source = env if env is not None else os.environ
    profile = source.get("USERPROFILE", "")
    return {
        "roaming": source.get("APPDATA", ""),
        "local": source.get("LOCALAPPDATA", ""),
        "programdata": source.get("ProgramData", r"C:\ProgramData"),
        "documents": os.path.join(profile, "Documents") if profile else "",
        "start_menu": os.path.join(
            source.get("APPDATA", ""),
            r"Microsoft\Windows\Start Menu\Programs",
        ),
        "start_menu_common": r"C:\ProgramData\Microsoft\Windows\Start Menu\Programs",
        "desktop": os.path.join(profile, "Desktop") if profile else "",
        "desktop_common": r"C:\Users\Public\Desktop",
        "startup": os.path.join(
            source.get("APPDATA", ""),
            r"Microsoft\Windows\Start Menu\Programs\Startup",
        ),
        "startup_common": (
            r"C:\ProgramData\Microsoft\Windows\Start Menu\Programs\Startup"
        ),
    }


def scan_leftovers(
    app: InstalledApp,
    roots: dict[str, str] | None = None,
    include_registry: bool = True,
    env: dict[str, str] | None = None,
    startup_entries: list | None = None,
    scheduled_tasks: list | None = None,
) -> list[LeftoverItem]:
    """アンインストール後に残りやすい場所を調べ、候補一覧を返す。

    削除は行わない。確信度 high のものだけ初期チェック状態にする。
    """
    scan_roots = roots if roots is not None else default_scan_roots(env)
    items: dict[str, LeftoverItem] = {}

    def add(item: LeftoverItem) -> None:
        key = os.path.normcase(os.path.normpath(item.path)) if item.kind != "registry" else item.path.lower()
        existing = items.get(key)
        if existing is None or (
            existing.confidence != "high" and item.confidence == "high"
        ):
            item.checked = item.confidence == "high"
            items[key] = item

    # ------------------
    # インストール先フォルダ
    # ------------------
    location = app.install_location
    if location and os.path.isdir(location) and not is_protected(location, env):
        add(
            LeftoverItem(
                kind="folder",
                path=location,
                reason="インストール先フォルダが残っています",
                confidence="high",
                size_bytes=folder_size(location),
            )
        )

    # ------------------
    # Store アプリのデータフォルダ（Local\Packages\<FamilyName>）
    # ------------------
    if app.is_store and app.package_family_name:
        local_root = scan_roots.get("local", "")
        if local_root:
            packages_dir = os.path.join(
                local_root, "Packages", app.package_family_name
            )
            if os.path.isdir(packages_dir) and not is_protected(
                packages_dir, env
            ):
                add(
                    LeftoverItem(
                        kind="folder",
                        path=packages_dir,
                        reason="Storeアプリのデータフォルダ（設定・保存データ）",
                        confidence="high",
                        size_bytes=folder_size(packages_dir),
                    )
                )

    # ------------------
    # AppData / ProgramData / Documents の直下と発行元フォルダ内
    # ------------------
    base_labels = {
        "roaming": "AppData (Roaming)",
        "local": "AppData (Local)",
        "programdata": "ProgramData",
        "documents": "ドキュメント",
    }
    for root_key, label in base_labels.items():
        base = scan_roots.get(root_key, "")
        if not base or not os.path.isdir(base):
            continue
        try:
            children = list(os.scandir(base))
        except OSError:
            continue
        for child in children:
            if not child.is_dir(follow_symlinks=False):
                continue
            match = _names_match(child.name, app)
            if match:
                confidence = match
                reason = f"{label} にアプリ名と一致するフォルダ"
                if root_key == "documents":
                    # ユーザーデータの可能性があるため初期チェックはしない
                    confidence = "medium"
                    reason = f"{label} のフォルダ（ユーザーデータの可能性あり）"
                if not is_protected(child.path, env):
                    add(
                        LeftoverItem(
                            kind="folder",
                            path=child.path,
                            reason=reason,
                            confidence=confidence,
                            size_bytes=folder_size(child.path),
                        )
                    )
                continue
            # 発行元フォルダの中のアプリ名フォルダ
            if app.publisher and normalize_name(child.name) == normalize_name(
                app.publisher
            ):
                try:
                    sub_children = list(os.scandir(child.path))
                except OSError:
                    continue
                for sub in sub_children:
                    if sub.is_dir(follow_symlinks=False) and _names_match(
                        sub.name, app
                    ):
                        if not is_protected(sub.path, env):
                            add(
                                LeftoverItem(
                                    kind="folder",
                                    path=sub.path,
                                    reason=f"{label} の発行元フォルダ内",
                                    confidence="high",
                                    size_bytes=folder_size(sub.path),
                                )
                            )

    # ------------------
    # スタートメニューとデスクトップのショートカット
    # ------------------
    for root_key in ("start_menu", "start_menu_common", "desktop", "desktop_common"):
        base = scan_roots.get(root_key, "")
        if not base or not os.path.isdir(base):
            continue
        for dirpath, dirnames, filenames in os.walk(base):
            depth = dirpath[len(base):].count(os.sep)
            if depth > 3:
                dirnames[:] = []
                continue
            for filename in filenames:
                if not filename.lower().endswith(".lnk"):
                    continue
                stem = filename[:-4]
                match = _names_match(stem, app)
                if match:
                    add(
                        LeftoverItem(
                            kind="shortcut",
                            path=os.path.join(dirpath, filename),
                            reason="アプリ名のショートカット",
                            confidence=match,
                        )
                    )
            # アプリ名のスタートメニューフォルダ
            for dirname in list(dirnames):
                if _names_match(dirname, app) == "high":
                    folder_path = os.path.join(dirpath, dirname)
                    add(
                        LeftoverItem(
                            kind="folder",
                            path=folder_path,
                            reason="スタートメニューのアプリ名フォルダ",
                            confidence="high",
                        )
                    )

    # ------------------
    # スタートアップフォルダのショートカット（リンク先で判定）
    # ------------------
    for root_key in ("startup", "startup_common"):
        base = scan_roots.get(root_key, "")
        if not base or not os.path.isdir(base):
            continue
        try:
            entries = list(os.scandir(base))
        except OSError:
            continue
        for entry in entries:
            if not entry.name.lower().endswith(".lnk"):
                continue
            target = extract_lnk_target(entry.path)
            if target and _path_belongs_to_app(target, app, env):
                add(
                    LeftoverItem(
                        kind="shortcut",
                        path=entry.path,
                        reason="スタートアップのショートカット",
                        confidence="high",
                    )
                )
            elif _names_match(entry.name[:-4], app) == "high":
                add(
                    LeftoverItem(
                        kind="shortcut",
                        path=entry.path,
                        reason="スタートアップのショートカット（名前一致）",
                        confidence="medium",
                    )
                )

    # ------------------
    # スタートアップ登録（Run / RunOnce キー）
    # ------------------
    entries = startup_entries
    if entries is None and include_registry and winreg is not None:
        entries = list_startup_entries()
    for entry in entries or []:
        confidence = _startup_entry_confidence(entry, app, env)
        if confidence:
            add(
                LeftoverItem(
                    kind="startup",
                    path=(
                        f"{entry.hive}\\{entry.key_path}"
                        f"  [{entry.value_name}]"
                    ),
                    reason=f"スタートアップ登録: {entry.command}",
                    confidence=confidence,
                    registry_hive=entry.hive,
                    registry_view=entry.view,
                    registry_key=entry.key_path,
                    registry_value_name=entry.value_name,
                )
            )

    # ------------------
    # タスクスケジューラ
    # ------------------
    tasks = scheduled_tasks
    if tasks is None and include_registry and sys.platform == "win32":
        try:
            tasks = list_scheduled_tasks()
        except Exception:
            tasks = []
    for task in tasks or []:
        if _task_belongs_to_app(task, app, env):
            add(
                LeftoverItem(
                    kind="task",
                    path=f"{task.task_path}{task.name}",
                    reason=f"タスクスケジューラ: {task.execute}",
                    confidence="high",
                    task_name=task.name,
                    task_path=task.task_path,
                )
            )

    # ------------------
    # レジストリ
    # ------------------
    if include_registry and winreg is not None:
        for item in _scan_registry_leftovers(app):
            add(item)

    order = {"high": 0, "medium": 1}
    return sorted(
        items.values(),
        key=lambda i: (order.get(i.confidence, 2), i.kind, i.path.lower()),
    )


def _registry_key_exists(hive_name: str, subkey: str, view: int) -> bool:
    if winreg is None:
        return False
    hive = (
        winreg.HKEY_LOCAL_MACHINE
        if hive_name == "HKLM"
        else winreg.HKEY_CURRENT_USER
    )
    flag = winreg.KEY_WOW64_64KEY if view == 64 else winreg.KEY_WOW64_32KEY
    try:
        with winreg.OpenKey(hive, subkey, 0, winreg.KEY_READ | flag):
            return True
    except OSError:
        return False


def _scan_registry_leftovers(app: InstalledApp) -> list[LeftoverItem]:
    items: list[LeftoverItem] = []
    candidates: list[tuple[str, str, int, str, str]] = []

    if app.registry_hive and app.registry_key:
        candidates.append(
            (
                app.registry_hive,
                f"{UNINSTALL_KEY}\\{app.registry_key}",
                app.registry_view,
                "アンインストール情報のエントリ",
                "high",
            )
        )
    for hive in ("HKCU", "HKLM"):
        for view in (64, 32):
            if app.publisher:
                candidates.append(
                    (
                        hive,
                        f"SOFTWARE\\{app.publisher}\\{app.name}",
                        view,
                        "発行元配下の設定キー",
                        "medium",
                    )
                )
            candidates.append(
                (
                    hive,
                    f"SOFTWARE\\{app.name}",
                    view,
                    "アプリ名の設定キー",
                    "medium",
                )
            )

    seen: set[tuple[str, str, int]] = set()
    for hive, subkey, view, reason, confidence in candidates:
        marker = (hive, subkey.lower(), view)
        if marker in seen:
            continue
        seen.add(marker)
        if _registry_key_exists(hive, subkey, view):
            items.append(
                LeftoverItem(
                    kind="registry",
                    path=f"{hive}\\{subkey}" + ("" if view == 64 else " (32bit)"),
                    reason=reason,
                    confidence=confidence,
                    registry_hive=hive,
                    registry_view=view,
                )
            )
    return items


# ------------------
# 削除（ゴミ箱とレジストリ）
# ------------------


def send_to_recycle_bin(paths: list[str]) -> tuple[bool, str]:
    """ファイル・フォルダをゴミ箱へ送る（完全削除はしない）。"""
    if sys.platform != "win32":
        return False, "Windows 以外では削除できません"
    import ctypes
    from ctypes import wintypes

    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [
            ("hwnd", wintypes.HWND),
            ("wFunc", wintypes.UINT),
            ("pFrom", wintypes.LPCWSTR),
            ("pTo", wintypes.LPCWSTR),
            ("fFlags", ctypes.c_ushort),
            ("fAnyOperationsAborted", wintypes.BOOL),
            ("hNameMappings", ctypes.c_void_p),
            ("lpszProgressTitle", wintypes.LPCWSTR),
        ]

    FO_DELETE = 0x0003
    FOF_ALLOWUNDO = 0x0040
    FOF_NOCONFIRMATION = 0x0010
    FOF_SILENT = 0x0004
    FOF_NOERRORUI = 0x0400

    joined = "\0".join(os.path.abspath(p) for p in paths) + "\0\0"
    operation = SHFILEOPSTRUCTW()
    operation.wFunc = FO_DELETE
    operation.pFrom = joined
    operation.fFlags = (
        FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT | FOF_NOERRORUI
    )
    result = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(operation))
    if result != 0:
        return False, f"ゴミ箱への移動に失敗しました（コード {result}）"
    if operation.fAnyOperationsAborted:
        return False, "操作が中断されました"
    return True, ""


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


def delete_registry_key(hive_name: str, subkey: str, view: int) -> None:
    """レジストリキーを子キーごと削除する。"""
    if winreg is None:
        raise OSError("Windows 以外では削除できません")
    hive = (
        winreg.HKEY_LOCAL_MACHINE
        if hive_name == "HKLM"
        else winreg.HKEY_CURRENT_USER
    )
    flag = winreg.KEY_WOW64_64KEY if view == 64 else winreg.KEY_WOW64_32KEY

    def delete_recursive(path: str) -> None:
        with winreg.OpenKey(hive, path, 0, winreg.KEY_ALL_ACCESS | flag) as key:
            while True:
                try:
                    child = winreg.EnumKey(key, 0)
                except OSError:
                    break
                delete_recursive(f"{path}\\{child}")
        winreg.DeleteKeyEx(hive, path, flag, 0)

    delete_recursive(subkey)


def parse_registry_item_path(item: LeftoverItem) -> tuple[str, str]:
    """LeftoverItem の表示パスから hive とサブキーを取り出す。"""
    path = item.path
    if path.endswith(" (32bit)"):
        path = path[: -len(" (32bit)")]
    hive, _, subkey = path.partition("\\")
    return hive, subkey


# ------------------
# 実行中プロセスの検出と終了（強制削除用）
# ------------------


@dataclass
class RunningProcess:
    """実行中プロセス1件。"""

    pid: int
    name: str
    exe_path: str = ""


# 絶対に終了させないシステムプロセス
_PROTECTED_PROCESS_NAMES = {
    "system", "registry", "smss.exe", "csrss.exe", "wininit.exe",
    "winlogon.exe", "services.exe", "lsass.exe", "svchost.exe",
    "dwm.exe", "explorer.exe", "taskhostw.exe", "conhost.exe",
    "fontdrvhost.exe", "sihost.exe", "ctfmon.exe", "spoolsv.exe",
    "searchindexer.exe", "securityhealthservice.exe", "msmpeng.exe",
    "mabuuninstaller.exe",
}


def _norm_path(path: str) -> str:
    if not path:
        return ""
    normalized = path.replace("/", "\\").strip().rstrip("\\")
    return normalized.lower()


def find_app_processes(
    app: InstalledApp,
    processes: list[RunningProcess] | None = None,
    own_pid: int | None = None,
    env: dict[str, str] | None = None,
) -> list[RunningProcess]:
    """アプリに属する実行中プロセスを探す。

    判定は「実行ファイルがインストール先フォルダ配下にある」か
    「DisplayIcon の実行ファイルと一致する」場合だけ。
    名前だけの一致では拾わない（同名の別アプリを止めないため）。
    """
    if processes is None:
        processes = list_running_processes()
    own = os.getpid() if own_pid is None else own_pid
    install_dir = _norm_path(app.install_location)
    icon_exe = _norm_path(clean_path_value(app.display_icon))
    system_root = _norm_path(
        (env or os.environ).get("SystemRoot", r"C:\Windows")
    )

    result: list[RunningProcess] = []
    for process in processes:
        if process.pid in (0, 4, own):
            continue
        if process.name.lower() in _PROTECTED_PROCESS_NAMES:
            continue
        exe = _norm_path(process.exe_path)
        if not exe:
            continue
        if system_root and (
            exe == system_root or exe.startswith(system_root + "\\")
        ):
            continue
        under_install = bool(
            install_dir
            and not is_protected(app.install_location, env)
            and exe.startswith(install_dir + "\\")
        )
        exact_icon = bool(
            icon_exe and icon_exe.endswith(".exe") and exe == icon_exe
        )
        if under_install or exact_icon:
            result.append(process)
    return sorted(result, key=lambda p: (p.name.lower(), p.pid))


def list_running_processes() -> list[RunningProcess]:
    """Toolhelp スナップショットで全プロセスと実行ファイルパスを列挙する。"""
    if sys.platform != "win32":
        return []
    import ctypes
    from ctypes import wintypes

    class PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
            ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", ctypes.c_long),
            ("dwFlags", wintypes.DWORD),
            ("szExeFile", wintypes.WCHAR * 260),
        ]

    kernel32 = ctypes.windll.kernel32
    TH32CS_SNAPPROCESS = 0x00000002
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

    snapshot = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if snapshot == INVALID_HANDLE_VALUE:
        return []
    processes: list[RunningProcess] = []
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        if not kernel32.Process32FirstW(snapshot, ctypes.byref(entry)):
            return []
        while True:
            pid = int(entry.th32ProcessID)
            name = entry.szExeFile
            exe_path = ""
            handle = kernel32.OpenProcess(
                PROCESS_QUERY_LIMITED_INFORMATION, False, pid
            )
            if handle:
                try:
                    buffer = ctypes.create_unicode_buffer(32768)
                    size = wintypes.DWORD(len(buffer))
                    if kernel32.QueryFullProcessImageNameW(
                        handle, 0, buffer, ctypes.byref(size)
                    ):
                        exe_path = buffer.value
                finally:
                    kernel32.CloseHandle(handle)
            processes.append(
                RunningProcess(pid=pid, name=name, exe_path=exe_path)
            )
            if not kernel32.Process32NextW(snapshot, ctypes.byref(entry)):
                break
    finally:
        kernel32.CloseHandle(snapshot)
    return processes


def kill_processes(
    processes: list[RunningProcess],
) -> tuple[list[RunningProcess], list[str]]:
    """プロセスを強制終了し、(成功一覧, 失敗メッセージ一覧) を返す。"""
    if sys.platform != "win32":
        return [], ["Windows 以外ではプロセスを終了できません"]
    import ctypes

    kernel32 = ctypes.windll.kernel32
    PROCESS_TERMINATE = 0x0001
    SYNCHRONIZE = 0x00100000
    WAIT_OBJECT_0 = 0x00000000

    killed: list[RunningProcess] = []
    failures: list[str] = []
    for process in processes:
        if process.name.lower() in _PROTECTED_PROCESS_NAMES:
            failures.append(f"{process.name}（PID {process.pid}）は保護対象です")
            continue
        handle = kernel32.OpenProcess(
            PROCESS_TERMINATE | SYNCHRONIZE, False, process.pid
        )
        if not handle:
            failures.append(
                f"{process.name}（PID {process.pid}）を開けませんでした"
                "（権限不足の可能性）"
            )
            continue
        try:
            if not kernel32.TerminateProcess(handle, 1):
                failures.append(
                    f"{process.name}（PID {process.pid}）を終了できませんでした"
                )
                continue
            wait = kernel32.WaitForSingleObject(handle, 3000)
            if wait == WAIT_OBJECT_0:
                killed.append(process)
            else:
                failures.append(
                    f"{process.name}（PID {process.pid}）の終了を確認できませんでした"
                )
        finally:
            kernel32.CloseHandle(handle)
    return killed, failures



# ------------------
# Windowsサービスの検出・停止・削除（強制削除用）
# ------------------


@dataclass
class WindowsService:
    """Windowsサービス1件。"""

    name: str
    display_name: str = ""
    binary_path: str = ""
    service_dll: str = ""
    state: str = ""  # running / stopped / その他 / 不明
    start_mode: str = ""
    pid: int = 0

    @property
    def label(self) -> str:
        if self.display_name and self.display_name != self.name:
            return f"{self.display_name}（{self.name}）"
        return self.name


# 絶対に止めない・消さない中核サービス
_PROTECTED_SERVICE_NAMES = {
    "rpcss", "dcomlaunch", "rpceptmapper", "plugplay", "power",
    "profsvc", "usermanager", "eventlog", "eventsystem", "schedule",
    "winmgmt", "cryptsvc", "dnscache", "dhcp", "nlasvc", "netprofm",
    "lanmanserver", "lanmanworkstation", "themes", "audiosrv",
    "audioendpointbuilder", "bits", "wuauserv", "trustedinstaller",
    "spooler", "windefend", "securityhealthservice", "sense",
    "wscsvc", "mpssvc", "bfe", "firewallapi", "samss", "lsm",
    "gpsvc", "sens", "shellhwdetection", "sysmain", "diagsvc",
    "diagnosticshub.standardcollector.service", "wdiservicehost",
    "wdisystemhost", "brokerinfrastructure", "systemeventsbroker",
    "coremessagingregistrar", "dcomlaunch", "ncbservice",
}


def parse_service_image_path(raw: str) -> str:
    """サービスの ImagePath から実行ファイルのパスだけを取り出す。"""
    text = os.path.expandvars(str(raw or "").strip())
    if text.startswith("\\??\\"):
        text = text[4:]
    if text.startswith('"'):
        end = text.find('"', 1)
        if end > 0:
            return text[1:end]
    match = re.search(r"^(.+?\.(?:exe|dll|sys))\b", text, re.IGNORECASE)
    if match:
        return match.group(1).strip()
    return text.split(" ")[0].strip()


def find_app_services(
    app: InstalledApp,
    services: list[WindowsService] | None = None,
    env: dict[str, str] | None = None,
) -> list[WindowsService]:
    """アプリに属するWindowsサービスを探す。

    判定は「サービスの実行ファイル（または ServiceDll）が
    インストール先フォルダ配下にある」場合だけ。
    名前だけの一致では拾わない。
    """
    if services is None:
        services = list_windows_services()
    install_dir = _norm_path(app.install_location)
    if not install_dir or is_protected(app.install_location, env):
        return []
    system_root = _norm_path(
        (env or os.environ).get("SystemRoot", r"C:\Windows")
    )
    result: list[WindowsService] = []
    for service in services:
        if service.name.lower() in _PROTECTED_SERVICE_NAMES:
            continue
        for candidate in (service.binary_path, service.service_dll):
            path = _norm_path(candidate)
            if not path:
                continue
            if system_root and path.startswith(system_root + "\\"):
                continue
            if path.startswith(install_dir + "\\"):
                result.append(service)
                break
    return sorted(result, key=lambda s: s.name.lower())


def list_windows_services() -> list[WindowsService]:
    """レジストリからサービス一覧（ImagePath・ServiceDll等）を読む。"""
    if winreg is None:
        return []
    services_key = r"SYSTEM\CurrentControlSet\Services"
    start_modes = {0: "ブート", 1: "システム", 2: "自動", 3: "手動", 4: "無効"}
    services: list[WindowsService] = []
    try:
        root = winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE, services_key, 0, winreg.KEY_READ
        )
    except OSError:
        return []
    with root:
        index = 0
        while True:
            try:
                name = winreg.EnumKey(root, index)
            except OSError:
                break
            index += 1
            try:
                sub = winreg.OpenKey(root, name, 0, winreg.KEY_READ)
            except OSError:
                continue
            values: dict[str, object] = {}
            with sub:
                value_index = 0
                while True:
                    try:
                        value_name, value_data, _ = winreg.EnumValue(
                            sub, value_index
                        )
                    except OSError:
                        break
                    value_index += 1
                    values[value_name] = value_data
                service_dll = ""
                try:
                    with winreg.OpenKey(
                        sub, "Parameters", 0, winreg.KEY_READ
                    ) as params:
                        service_dll = str(
                            winreg.QueryValueEx(params, "ServiceDll")[0]
                        )
                except OSError:
                    service_dll = ""
            image_path = str(values.get("ImagePath") or "")
            if not image_path and not service_dll:
                continue
            display_name = str(values.get("DisplayName") or "").strip()
            if display_name.startswith("@"):
                display_name = ""
            try:
                start_mode = start_modes.get(int(values.get("Start")), "")
            except (TypeError, ValueError):
                start_mode = ""
            services.append(
                WindowsService(
                    name=name,
                    display_name=display_name,
                    binary_path=parse_service_image_path(image_path),
                    service_dll=parse_service_image_path(service_dll),
                    start_mode=start_mode,
                )
            )
    return services


def parse_sc_query(text: str) -> tuple[str, int]:
    """sc.exe queryex の出力から (状態, PID) を取り出す。"""
    state = ""
    pid = 0
    state_match = re.search(r"STATE\s*:\s*(\d+)", text or "")
    if state_match:
        code = int(state_match.group(1))
        state = {
            1: "stopped",
            2: "starting",
            3: "stopping",
            4: "running",
            5: "continuing",
            6: "pausing",
            7: "paused",
        }.get(code, "")
    pid_match = re.search(r"PID\s*:\s*(\d+)", text or "")
    if pid_match:
        pid = int(pid_match.group(1))
    return state, pid


def _run_sc(args: list[str]) -> tuple[int, str]:
    completed = subprocess.run(
        ["sc.exe"] + args,
        capture_output=True,
        timeout=30,
    )
    output = completed.stdout.decode("utf-8", errors="replace")
    if not output.strip():
        output = completed.stdout.decode("cp932", errors="replace")
    return completed.returncode, output


def query_service_state(
    service: WindowsService,
    runner=None,
) -> WindowsService:
    run = runner or _run_sc
    try:
        code, output = run(["queryex", service.name])
    except Exception:
        return service
    if code == 0:
        service.state, service.pid = parse_sc_query(output)
    return service


def stop_and_delete_services(
    services: list[WindowsService],
    backup_dir: str | None = None,
    runner=None,
    sleep=None,
) -> tuple[list[WindowsService], list[str]]:
    """サービスを停止して削除する。(成功一覧, 失敗メッセージ一覧) を返す。

    削除前にレジストリキーを .reg バックアップする（backup_dir 指定時）。
    """
    import time as _time

    run = runner or _run_sc
    wait = sleep or _time.sleep
    done: list[WindowsService] = []
    failures: list[str] = []

    for service in services:
        if service.name.lower() in _PROTECTED_SERVICE_NAMES:
            failures.append(f"{service.label} は保護対象のため触りません")
            continue
        if not re.fullmatch(r"[A-Za-z0-9_.\- ]+", service.name):
            failures.append(f"{service.label} は名前が不正なため触りません")
            continue

        # 削除前にバックアップ
        if backup_dir and sys.platform == "win32":
            try:
                backup_registry_key(
                    "HKLM",
                    rf"SYSTEM\CurrentControlSet\Services\{service.name}",
                    64,
                    backup_dir,
                )
            except Exception as exc:
                failures.append(
                    f"{service.label} のバックアップに失敗: {exc}"
                )
                continue

        # 停止（すでに止まっていればそのまま）
        query_service_state(service, runner=run)
        if service.state not in ("stopped", ""):
            code, _output = run(["stop", service.name])
            if code not in (0, 1062):  # 1062 = すでに停止中
                failures.append(
                    f"{service.label} を停止できませんでした"
                    f"（sc stop コード {code}）"
                )
            else:
                for _ in range(20):
                    query_service_state(service, runner=run)
                    if service.state in ("stopped", ""):
                        break
                    wait(0.5)

        # 削除
        code, _output = run(["delete", service.name])
        if code in (0, 1060):  # 1060 = すでに存在しない
            done.append(service)
        elif code == 1072:  # 削除予約済み（再起動で消える）
            done.append(service)
            failures.append(
                f"{service.label} は削除予約済みです。再起動で消えます"
            )
        else:
            failures.append(
                f"{service.label} を削除できませんでした"
                f"（sc delete コード {code}）"
            )
    return done, failures



# ------------------
# スタートアップ登録とタスクスケジューラの検出・削除
# ------------------


@dataclass
class StartupEntry:
    """Run / RunOnce キーのスタートアップ登録1件。"""

    hive: str
    view: int
    key_path: str
    value_name: str
    command: str


@dataclass
class ScheduledTask:
    """タスクスケジューラのタスク1件。"""

    name: str
    task_path: str = "\\"
    execute: str = ""
    arguments: str = ""
    state: str = ""


def _path_belongs_to_app(
    path: str,
    app: InstalledApp,
    env: dict[str, str] | None = None,
) -> bool:
    """パスがアプリのインストール先配下か、アイコンの実行ファイルと一致するか。"""
    target = _norm_path(parse_service_image_path(path))
    if not target:
        return False
    system_root = _norm_path(
        (env or os.environ).get("SystemRoot", r"C:\Windows")
    )
    if system_root and target.startswith(system_root + "\\"):
        return False
    install_dir = _norm_path(app.install_location)
    if (
        install_dir
        and not is_protected(app.install_location, env)
        and target.startswith(install_dir + "\\")
    ):
        return True
    icon_exe = _norm_path(clean_path_value(app.display_icon))
    return bool(icon_exe and icon_exe.endswith(".exe") and target == icon_exe)


def extract_lnk_target(lnk_path: str) -> str:
    """ショートカット（.lnk）からリンク先パスをざっくり取り出す。"""
    try:
        data = open(lnk_path, "rb").read()
    except OSError:
        return ""
    # UTF-16LE で埋め込まれたドライブパスを探す
    text = data.decode("utf-16le", errors="ignore")
    candidates = re.findall(
        r"[A-Za-z]:\\[^\x00-\x1f\"<>|*?]{1,260}?\.(?:exe|bat|cmd|com)",
        text,
        re.IGNORECASE,
    )
    if candidates:
        return max(candidates, key=len)
    ascii_text = data.decode("latin1", errors="ignore")
    candidates = re.findall(
        r"[A-Za-z]:\\[^\x00-\x1f\"<>|*?]{1,260}?\.(?:exe|bat|cmd|com)",
        ascii_text,
        re.IGNORECASE,
    )
    return max(candidates, key=len) if candidates else ""


_RUN_KEYS = [
    r"SOFTWARE\Microsoft\Windows\CurrentVersion\Run",
    r"SOFTWARE\Microsoft\Windows\CurrentVersion\RunOnce",
]


def list_startup_entries() -> list[StartupEntry]:
    """HKCU / HKLM の Run / RunOnce（64bit・32bit）を読む。"""
    if winreg is None:
        return []
    entries: list[StartupEntry] = []
    sources = [
        (winreg.HKEY_CURRENT_USER, "HKCU", 64, winreg.KEY_WOW64_64KEY),
        (winreg.HKEY_CURRENT_USER, "HKCU", 32, winreg.KEY_WOW64_32KEY),
        (winreg.HKEY_LOCAL_MACHINE, "HKLM", 64, winreg.KEY_WOW64_64KEY),
        (winreg.HKEY_LOCAL_MACHINE, "HKLM", 32, winreg.KEY_WOW64_32KEY),
    ]
    for hive_handle, hive_name, view, view_flag in sources:
        for key_path in _RUN_KEYS:
            try:
                key = winreg.OpenKey(
                    hive_handle, key_path, 0, winreg.KEY_READ | view_flag
                )
            except OSError:
                continue
            with key:
                index = 0
                while True:
                    try:
                        value_name, value_data, _ = winreg.EnumValue(
                            key, index
                        )
                    except OSError:
                        break
                    index += 1
                    if isinstance(value_data, str) and value_data.strip():
                        entries.append(
                            StartupEntry(
                                hive=hive_name,
                                view=view,
                                key_path=key_path,
                                value_name=value_name,
                                command=value_data.strip(),
                            )
                        )
    return entries


def _startup_entry_confidence(
    entry: StartupEntry,
    app: InstalledApp,
    env: dict[str, str] | None = None,
) -> str | None:
    if _path_belongs_to_app(entry.command, app, env):
        return "high"
    # 名前が一致し、実行ファイルがすでに無いものは壊れた残骸として中
    exe = parse_service_image_path(entry.command)
    if (
        _names_match(entry.value_name, app) == "high"
        and exe
        and not os.path.exists(os.path.expandvars(exe))
    ):
        return "medium"
    return None


def delete_startup_entry(
    hive: str,
    key_path: str,
    value_name: str,
    view: int,
    backup_dir: str | None = None,
) -> None:
    """Run キーの値を、バックアップ後に削除する。

    StartupApproved 側の有効/無効記録も一緒に消す。
    """
    if winreg is None:
        raise OSError("Windows 以外では削除できません")
    if backup_dir:
        backup_registry_key(hive, key_path, view, backup_dir)
    hive_handle = (
        winreg.HKEY_LOCAL_MACHINE
        if hive == "HKLM"
        else winreg.HKEY_CURRENT_USER
    )
    flag = winreg.KEY_WOW64_64KEY if view == 64 else winreg.KEY_WOW64_32KEY
    with winreg.OpenKey(
        hive_handle, key_path, 0, winreg.KEY_SET_VALUE | flag
    ) as key:
        winreg.DeleteValue(key, value_name)
    # StartupApproved の記録も掃除する（無くてもよい）
    leaf = key_path.rsplit("\\", 1)[-1]
    approved_key = (
        r"SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer"
        rf"\StartupApproved\{leaf}"
    )
    try:
        with winreg.OpenKey(
            hive_handle, approved_key, 0, winreg.KEY_SET_VALUE | flag
        ) as key:
            winreg.DeleteValue(key, value_name)
    except OSError:
        pass


def parse_scheduled_tasks(data) -> list[ScheduledTask]:
    """Get-ScheduledTask の JSON 由来データを ScheduledTask へ変換する。"""
    if isinstance(data, dict):
        data = [data]
    tasks: list[ScheduledTask] = []
    for item in data or []:
        if not isinstance(item, dict):
            continue
        name = str(item.get("TaskName") or "").strip()
        if not name:
            continue
        tasks.append(
            ScheduledTask(
                name=name,
                task_path=str(item.get("TaskPath") or "\\"),
                execute=str(item.get("Execute") or "").strip(),
                arguments=str(item.get("Arguments") or "").strip(),
                state=str(item.get("State") or "").strip(),
            )
        )
    return tasks


_TASK_LIST_SCRIPT = r"""
[Console]::OutputEncoding = [Text.Encoding]::UTF8
Get-ScheduledTask | ForEach-Object {
  $task = $_
  foreach ($action in $task.Actions) {
    if ($action.Execute) {
      [pscustomobject]@{
        TaskName = $task.TaskName
        TaskPath = $task.TaskPath
        State = $task.State.ToString()
        Execute = $action.Execute
        Arguments = $action.Arguments
      }
    }
  }
} | ConvertTo-Json -Depth 3 -Compress
"""


def list_scheduled_tasks() -> list[ScheduledTask]:
    """PowerShell の Get-ScheduledTask でタスク一覧を取得する。"""
    if sys.platform != "win32":
        return []
    import json

    completed = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-Command",
            _TASK_LIST_SCRIPT,
        ],
        capture_output=True,
        timeout=90,
    )
    if completed.returncode != 0:
        raise OSError(
            completed.stderr.decode("utf-8", errors="replace").strip()
            or "Get-ScheduledTask に失敗しました"
        )
    text = completed.stdout.decode("utf-8", errors="replace").strip()
    if not text:
        return []
    return parse_scheduled_tasks(json.loads(text))


def _task_belongs_to_app(
    task: ScheduledTask,
    app: InstalledApp,
    env: dict[str, str] | None = None,
) -> bool:
    # Microsoft の標準タスクには触らない
    if task.task_path.lower().startswith("\\microsoft\\"):
        return False
    return _path_belongs_to_app(task.execute, app, env)


def delete_scheduled_task(
    task: ScheduledTask,
    backup_dir: str | None = None,
    runner=None,
) -> None:
    """タスクを XML バックアップ後に削除する。"""
    if not re.fullmatch(r"[^\\/:*?\"<>|]+", task.name):
        raise OSError(f"タスク名が不正です: {task.name}")
    if not re.fullmatch(r"\\(?:[^\\/:*?\"<>|]+\\)*", task.task_path):
        raise OSError(f"タスクパスが不正です: {task.task_path}")
    run = runner or _default_task_runner
    if backup_dir and sys.platform == "win32":
        os.makedirs(backup_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        safe_name = re.sub(r"[^0-9A-Za-zぁ-んァ-ヶ一-龠._-]+", "_", task.name)
        backup_path = os.path.join(
            backup_dir, f"{stamp}-task-{safe_name}.xml"
        )
        script = (
            "Export-ScheduledTask "
            f"-TaskName '{task.name}' -TaskPath '{task.task_path}' "
            f"| Out-File -Encoding utf8 '{backup_path}'"
        )
        code, output = run(
            [
                "powershell.exe",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-Command",
                script,
            ]
        )
        if code != 0:
            raise OSError(output.strip() or "タスクのバックアップに失敗")
    full_name = f"{task.task_path}{task.name}"
    code, output = run(
        ["schtasks.exe", "/delete", "/tn", full_name, "/f"]
    )
    if code != 0:
        raise OSError(
            output.strip() or f"schtasks /delete コード {code}"
        )


def _default_task_runner(args: list[str]) -> tuple[int, str]:
    completed = subprocess.run(args, capture_output=True, timeout=60)
    output = completed.stdout.decode("utf-8", errors="replace")
    if not output.strip():
        output = completed.stdout.decode("cp932", errors="replace")
    if completed.returncode != 0 and not output.strip():
        output = completed.stderr.decode("utf-8", errors="replace")
    return completed.returncode, output



# ------------------
# エクスプローラーの右クリックメニュー連携
# ------------------

# 登録先（HKCU 配下なので管理者権限不要）
_CONTEXT_MENU_TARGETS = [
    (r"Software\Classes\exefile\shell", "実行ファイル"),
    (r"Software\Classes\lnkfile\shell", "ショートカット"),
    (r"Software\Classes\Directory\shell", "フォルダ"),
]

_CONTEXT_MENU_ENTRIES = [
    (
        "MabuUninstallerDelete",
        "Mabu Uninstallerで削除",
        "--uninstall-path",
    ),
    (
        "MabuUninstallerForce",
        "Mabu Uninstallerで強制削除（残骸スキャン）",
        "--force-path",
    ),
]


def context_menu_command(launcher: list[str], flag: str) -> str:
    """右クリックメニューに登録するコマンド文字列を作る。"""
    quoted = " ".join(f'"{part}"' for part in launcher)
    return f'{quoted} {flag} "%1"'


def is_context_menu_registered() -> bool:
    if winreg is None:
        return False
    key_path = (
        _CONTEXT_MENU_TARGETS[0][0]
        + "\\"
        + _CONTEXT_MENU_ENTRIES[0][0]
        + r"\command"
    )
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_READ
        ):
            return True
    except OSError:
        return False


def register_context_menu(
    launcher: list[str],
    icon_path: str = "",
) -> None:
    """exe・ショートカット・フォルダの右クリックメニューへ登録する。"""
    if winreg is None:
        raise OSError("Windows 以外では登録できません")
    if not icon_path:
        icon_path = launcher[0] if launcher else ""
    for shell_key, _label in _CONTEXT_MENU_TARGETS:
        for entry_name, entry_label, flag in _CONTEXT_MENU_ENTRIES:
            entry_key = f"{shell_key}\\{entry_name}"
            with winreg.CreateKey(
                winreg.HKEY_CURRENT_USER, entry_key
            ) as key:
                winreg.SetValueEx(key, "", 0, winreg.REG_SZ, entry_label)
                if icon_path:
                    icon_value = (
                        icon_path
                        if icon_path.lower().endswith(".ico")
                        else f"{icon_path},0"
                    )
                    winreg.SetValueEx(
                        key, "Icon", 0, winreg.REG_SZ, icon_value
                    )
            with winreg.CreateKey(
                winreg.HKEY_CURRENT_USER, entry_key + r"\command"
            ) as key:
                winreg.SetValueEx(
                    key,
                    "",
                    0,
                    winreg.REG_SZ,
                    context_menu_command(launcher, flag),
                )


def unregister_context_menu() -> None:
    """右クリックメニューの登録をすべて外す。"""
    if winreg is None:
        raise OSError("Windows 以外では解除できません")
    for shell_key, _label in _CONTEXT_MENU_TARGETS:
        for entry_name, _entry_label, _flag in _CONTEXT_MENU_ENTRIES:
            entry_key = f"{shell_key}\\{entry_name}"
            for subkey in (entry_key + r"\command", entry_key):
                try:
                    winreg.DeleteKey(winreg.HKEY_CURRENT_USER, subkey)
                except OSError:
                    pass


def find_app_for_path(
    apps: list[InstalledApp],
    path: str,
    env: dict[str, str] | None = None,
) -> InstalledApp | None:
    """右クリックされたパスに対応するインストール済みアプリを探す。

    インストール先フォルダ配下・フォルダ自体・アイコンの実行ファイル一致で判定し、
    複数当たる場合はインストール先が最も深い（具体的な）ものを選ぶ。
    """
    target = _norm_path(os.path.expandvars(path or ""))
    if not target:
        return None
    best: InstalledApp | None = None
    best_length = -1
    for app in apps:
        install_dir = _norm_path(app.install_location)
        icon_exe = _norm_path(clean_path_value(app.display_icon))
        matched = False
        score = 0
        if install_dir and not is_protected(app.install_location, env):
            if target == install_dir or target.startswith(
                install_dir + "\\"
            ):
                matched = True
                score = len(install_dir)
        if icon_exe and target == icon_exe:
            matched = True
            score = max(score, len(icon_exe))
        if matched and score > best_length:
            best = app
            best_length = score
    return best


def synthetic_app_for_path(path: str) -> InstalledApp:
    """一覧に無いパス向けに、残骸スキャン用の仮アプリ情報を作る。"""
    expanded = os.path.expandvars(path or "").replace("/", "\\")
    trimmed = expanded.rstrip("\\")
    if os.path.isdir(expanded) or not os.path.splitext(trimmed)[1]:
        install_location = trimmed
        name = trimmed.rsplit("\\", 1)[-1] or expanded
    else:
        install_location = trimmed.rsplit("\\", 1)[0] if "\\" in trimmed else ""
        stem = os.path.splitext(trimmed.rsplit("\\", 1)[-1])[0]
        folder_name = install_location.rsplit("\\", 1)[-1]
        name = folder_name or stem or expanded
    return InstalledApp(name=name, install_location=install_location)



# ------------------
# システムの復元ポイント
# ------------------


def restore_point_description(app_name: str) -> str:
    """復元ポイントの説明文を作る（長すぎる名前は切り詰める）。"""
    name = re.sub(r"[\r\n']+", " ", app_name or "").strip()
    description = f"Mabu Uninstaller: {name} の削除前"
    return description[:100]


def restore_point_command(description: str) -> list[str]:
    """Checkpoint-Computer を実行する PowerShell コマンドを作る。"""
    safe = description.replace("'", "''")
    script = (
        "[Console]::OutputEncoding = [Text.Encoding]::UTF8; "
        f"Checkpoint-Computer -Description '{safe}' "
        "-RestorePointType 'MODIFY_SETTINGS'"
    )
    return [
        "powershell.exe",
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-Command",
        script,
    ]


def should_create_restore_point(
    last_created_epoch: float,
    now_epoch: float,
    interval_hours: float = 24.0,
) -> bool:
    """24時間以内の作成済みポイントがあれば作り直さない。"""
    if last_created_epoch <= 0:
        return True
    return (now_epoch - last_created_epoch) >= interval_hours * 3600


def _restore_point_error_message(output: str) -> str:
    text = output.strip()
    lowered = text.lower()
    if "24" in text and (
        "restore point" in lowered or "復元ポイント" in text
    ):
        return (
            "24時間以内に復元ポイントが作成済みのため、新しく作れませんでした"
            "（Windows の制限）。既存のポイントで戻せます。"
        )
    if (
        "access is denied" in lowered
        or "アクセスが拒否" in text
        or "administrator" in lowered
        or "管理者" in text
    ):
        return (
            "管理者権限がないため復元ポイントを作れませんでした。"
            "「ファイル > 管理者で再起動」してから実行してください。"
        )
    if (
        "system restore" in lowered and "disabled" in lowered
    ) or "システムの復元" in text and "無効" in text:
        return (
            "システムの復元が無効になっています。"
            "「システムのプロパティ > システムの保護」で有効化してください。"
        )
    return text or "復元ポイントを作成できませんでした。"


def create_restore_point(
    app_name: str,
    runner=None,
) -> tuple[bool, str]:
    """復元ポイントを作成し、(成功したか, メッセージ) を返す。"""
    if runner is None and sys.platform != "win32":
        return False, "Windows 以外では復元ポイントを作成できません。"
    run = runner or _default_restore_runner
    description = restore_point_description(app_name)
    try:
        code, output = run(restore_point_command(description))
    except Exception as exc:
        return False, str(exc)
    if code == 0:
        return True, f"復元ポイントを作成しました: {description}"
    return False, _restore_point_error_message(output)


def _default_restore_runner(args: list[str]) -> tuple[int, str]:
    completed = subprocess.run(args, capture_output=True, timeout=300)
    output = completed.stdout.decode("utf-8", errors="replace")
    error = completed.stderr.decode("utf-8", errors="replace")
    if not error.strip():
        error = completed.stderr.decode("cp932", errors="replace")
    return completed.returncode, (output + "\n" + error).strip()



# ------------------
# 一括アンインストール
# ------------------


def dedupe_apps(apps: list[InstalledApp]) -> list[InstalledApp]:
    """同じアプリの重複を取り除く（順序は保つ）。"""
    seen: set[str] = set()
    result: list[InstalledApp] = []
    for app in apps:
        key = app.dedupe_key()
        if key in seen:
            continue
        seen.add(key)
        result.append(app)
    return result


def prepare_batch_commands(
    apps: list[InstalledApp],
    quiet: bool = False,
) -> list[tuple[InstalledApp, list[str]]]:
    """一括削除用に、各アプリのアンインストールコマンドを用意する。

    サイレント指定時は、対応しているアプリだけサイレントにし、
    未対応のものは通常実行へ落とす。コマンドが無いアプリは除外する。
    """
    plan: list[tuple[InstalledApp, list[str]]] = []
    for app in dedupe_apps(apps):
        if app.no_remove or not app.uninstall_string:
            continue
        command = _prepare_quiet_fallback(app, quiet)
        if command:
            plan.append((app, command))
    return plan


def _prepare_quiet_fallback(
    app: InstalledApp,
    quiet: bool,
) -> list[str]:
    if quiet:
        can_quiet = bool(app.quiet_uninstall_string) or (
            "msiexec" in app.uninstall_string.lower()
        )
        if can_quiet:
            return prepare_uninstall_command(app, quiet=True)
    return prepare_uninstall_command(app, quiet=False)


def merge_leftover_items(
    item_lists: list[list[LeftoverItem]],
) -> list[LeftoverItem]:
    """複数アプリ分の残骸候補を重複なくまとめる。"""
    merged: dict[str, LeftoverItem] = {}
    for items in item_lists:
        for item in items:
            key = f"{item.kind}|{_norm_path(item.path)}"
            existing = merged.get(key)
            if existing is None or (
                existing.confidence != "high"
                and item.confidence == "high"
            ):
                merged[key] = item
    order = {"high": 0, "medium": 1}
    return sorted(
        merged.values(),
        key=lambda i: (order.get(i.confidence, 2), i.kind, i.path.lower()),
    )




def dedupe_processes(
    processes: list[RunningProcess],
) -> list[RunningProcess]:
    """PID で重複を取り除く（複数アプリに属するプロセス対策）。"""
    seen: set[int] = set()
    result: list[RunningProcess] = []
    for process in processes:
        if process.pid in seen:
            continue
        seen.add(process.pid)
        result.append(process)
    return result


def dedupe_services(
    services: list[WindowsService],
) -> list[WindowsService]:
    """サービス名で重複を取り除く。"""
    seen: set[str] = set()
    result: list[WindowsService] = []
    for service in services:
        key = service.name.lower()
        if key in seen:
            continue
        seen.add(key)
        result.append(service)
    return result


# ------------------
# 削除履歴
# ------------------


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



# ------------------
# 一覧の書き出し
# ------------------


def export_apps(apps: list[InstalledApp], fmt: str) -> str:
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
    # テキスト形式
    lines = [f"インストール済みアプリ一覧（{len(apps)} 件）", ""]
    for app in apps:
        lines.append(
            f"{app.name}  {app.version}  {app.publisher}  "
            f"{format_size(app.size_bytes)}  {app.install_date}"
        )
    return "\n".join(lines) + "\n"


# ------------------
# Microsoft Store アプリ（Appx / MSIX）の一覧取得
# ------------------


def prettify_package_name(name: str) -> str:
    """Microsoft.WindowsCalculator のような内部名を表示らしく整える。"""
    text = name.strip()
    if "." in text:
        text = text.rsplit(".", 1)[-1]
    text = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", text)
    text = re.sub(r"(?<=[A-Z])(?=[A-Z][a-z])", " ", text)
    return text.strip() or name


def _publisher_from_dn(dn: str) -> str:
    """CN=Microsoft Corporation, O=... のような発行者名から CN を取り出す。"""
    match = re.search(r"CN=([^,]+)", dn or "")
    return match.group(1).strip() if match else (dn or "").strip()


def parse_store_packages(
    packages: list[dict],
    include_system: bool = False,
) -> list[InstalledApp]:
    """Get-AppxPackage の JSON 由来の辞書一覧を InstalledApp へ変換する。"""
    apps: list[InstalledApp] = []
    for package in packages:
        if not isinstance(package, dict):
            continue
        is_framework = bool(package.get("IsFramework"))
        is_resource = bool(package.get("IsResourcePackage"))
        non_removable = bool(package.get("NonRemovable"))
        signature = str(package.get("SignatureKind") or "")
        if not include_system and (
            is_framework
            or is_resource
            or non_removable
            or signature.lower() == "system"
        ):
            continue
        full_name = str(package.get("PackageFullName") or "").strip()
        if not full_name:
            continue
        display_name = str(package.get("DisplayName") or "").strip()
        internal_name = str(package.get("Name") or "").strip()
        name = display_name or prettify_package_name(internal_name)
        if not name:
            continue
        install_location = str(package.get("InstallLocation") or "").strip()
        install_date = ""
        if install_location and os.path.isdir(install_location):
            try:
                stamp = os.path.getctime(install_location)
                install_date = datetime.fromtimestamp(stamp).strftime(
                    "%Y-%m-%d"
                )
            except OSError:
                install_date = ""
        apps.append(
            InstalledApp(
                name=name,
                publisher=_publisher_from_dn(
                    str(package.get("Publisher") or "")
                ),
                version=str(package.get("Version") or "").strip(),
                install_date=install_date,
                install_location=install_location,
                uninstall_string=f"Remove-AppxPackage -Package {full_name}",
                system_component=is_framework or non_removable,
                no_remove=non_removable,
                is_store=True,
                package_full_name=full_name,
                package_family_name=str(
                    package.get("PackageFamilyName") or ""
                ).strip(),
            )
        )
    # 同名パッケージ（アーキテクチャ違い等）はバージョンが新しい方を残す
    by_family: dict[str, InstalledApp] = {}
    for app in apps:
        key = app.package_family_name or app.package_full_name
        existing = by_family.get(key)
        if existing is None or app.version > existing.version:
            by_family[key] = app
    return sorted(by_family.values(), key=lambda a: a.name.lower())


_STORE_LIST_SCRIPT = r"""
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$start = @{}
try {
  Get-StartApps | ForEach-Object {
    $family = ($_.AppID -split '!')[0]
    if ($family -and -not $start.ContainsKey($family)) {
      $start[$family] = $_.Name
    }
  }
} catch {}
Get-AppxPackage | ForEach-Object {
  [pscustomobject]@{
    Name = $_.Name
    PackageFullName = $_.PackageFullName
    PackageFamilyName = $_.PackageFamilyName
    Publisher = $_.Publisher
    Version = $_.Version.ToString()
    InstallLocation = $_.InstallLocation
    IsFramework = [bool]$_.IsFramework
    IsResourcePackage = [bool]$_.IsResourcePackage
    NonRemovable = [bool]$_.NonRemovable
    SignatureKind = $_.SignatureKind.ToString()
    DisplayName = $start[$_.PackageFamilyName]
  }
} | ConvertTo-Json -Depth 3 -Compress
"""


def load_store_apps(include_system: bool = False) -> list[InstalledApp]:
    """PowerShell の Get-AppxPackage で Store アプリ一覧を取得する。"""
    if sys.platform != "win32":
        return []
    import json

    completed = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-Command",
            _STORE_LIST_SCRIPT,
        ],
        capture_output=True,
        timeout=90,
    )
    if completed.returncode != 0:
        raise OSError(
            completed.stderr.decode("utf-8", errors="replace").strip()
            or "Get-AppxPackage に失敗しました"
        )
    text = completed.stdout.decode("utf-8", errors="replace").strip()
    if not text:
        return []
    data = json.loads(text)
    if isinstance(data, dict):
        data = [data]
    return parse_store_packages(data, include_system=include_system)


def demo_store_apps() -> list[InstalledApp]:
    samples = [
        ("Microsoft Store", "Microsoft Corporation", "22410.1401.9.0", 81920, "2026-11-02", "Microsoft.WindowsStore"),
        ("電卓", "Microsoft Corporation", "11.2409.0.0", 16384, "2026-12-14", "Microsoft.WindowsCalculator"),
        ("Spotify Music", "Spotify AB", "1.240.0.0", 358400, "2026-10-18", "SpotifyAB.SpotifyMusic"),
        ("WhatsApp", "WhatsApp Inc.", "2.2448.6.0", 204800, "2026-09-27", "5319275A.WhatsAppDesktop"),
        ("ペイント", "Microsoft Corporation", "11.2408.30.0", 49152, "2026-08-11", "Microsoft.Paint"),
        ("メモ帳", "Microsoft Corporation", "11.2410.21.0", 12288, "2026-12-15", "Microsoft.WindowsNotepad"),
        ("Xbox", "Microsoft Corporation", "2411.1001.8.0", 131072, "2026-07-30", "Microsoft.GamingApp"),
        ("天気", "Microsoft Corporation", "4.53.61431.0", 28672, "2026-06-19", "Microsoft.BingWeather"),
    ]
    apps = []
    for name, publisher, version, size_kb, date_text, internal in samples:
        family = f"{internal}_8wekyb3d8bbwe"
        full = f"{internal}_{version}_x64__8wekyb3d8bbwe"
        apps.append(
            InstalledApp(
                name=name,
                publisher=publisher,
                version=version,
                size_kb=size_kb,
                install_date=date_text,
                install_location=rf"C:\Program Files\WindowsApps\{full}",
                uninstall_string=f"Remove-AppxPackage -Package {full}",
                is_store=True,
                package_full_name=full,
                package_family_name=family,
            )
        )
    return apps



# ------------------
# デモ用データ（Windows 以外や画面確認用）
# ------------------


def demo_apps() -> list[InstalledApp]:
    samples = [
        ("MabuSnip", "Mabu Works", "0.2.0", 18432, "2026-12-16"),
        ("Visual Studio Code", "Microsoft Corporation", "1.96.2", 358400, "2026-12-01"),
        ("Google Chrome", "Google LLC", "131.0.6778.86", 1048576, "2026-11-20"),
        ("Discord", "Discord Inc.", "1.0.9173", 512000, "2026-11-15"),
        ("OBS Studio", "OBS Project", "31.0.0", 430080, "2026-10-30"),
        ("Steam", "Valve Corporation", "2.10.91.91", 2097152, "2026-09-12"),
        ("7-Zip 24.09 (x64)", "Igor Pavlov", "24.09", 5632, "2026-08-04"),
        ("VLC media player", "VideoLAN", "3.0.21", 163840, "2026-07-19"),
        ("Python 3.12.7 (64-bit)", "Python Software Foundation", "3.12.7", 102400, "2026-06-25"),
        ("Sample Launcher", "Example Project", "1.4.0", 25600, "2026-12-10"),
    ]
    apps = []
    for name, publisher, version, size_kb, date in samples:
        apps.append(
            InstalledApp(
                name=name,
                publisher=publisher,
                version=version,
                size_kb=size_kb,
                install_date=date,
                install_location=rf"C:\Program Files\{name}",
                uninstall_string=rf'"C:\Program Files\{name}\uninstall.exe"',
                registry_hive="HKLM",
                registry_key=name,
            )
        )
    return apps
