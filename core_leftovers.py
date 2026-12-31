# 📌 残骸スキャンと削除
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
    LeftoverItem,
    UNINSTALL_KEY,
    _names_match,
    is_protected,
    normalize_name,
    winreg,
)
from core_startup import (
    _path_belongs_to_app,
    _startup_entry_confidence,
    _task_belongs_to_app,
    extract_lnk_target,
    list_scheduled_tasks,
    list_startup_entries,
)

# 📌 残骸スキャン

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

    # 🚀 インストール先フォルダ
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

    # 📌 Store アプリのデータフォルダ（Local\Packages\<FamilyName>）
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

    # 📌 AppData / ProgramData / Documents の直下と発行元フォルダ内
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
                    # 👤 ユーザーデータの可能性があるため初期チェックはしない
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
            # 💡 発行元フォルダの中のアプリ名フォルダ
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

    # 📌 スタートメニューとデスクトップのショートカット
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
            # 💡 アプリ名のスタートメニューフォルダ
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

    # 📌 スタートアップフォルダのショートカット（リンク先で判定）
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

    # 📌 スタートアップ登録（Run / RunOnce キー）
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

    # 📌 タスクスケジューラ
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

    # 📌 レジストリ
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


# 📌 削除（ゴミ箱とレジストリ）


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


