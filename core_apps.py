# 📌 レジストリからの一覧取得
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
    UNINSTALL_KEY,
    clean_path_value,
    parse_install_date,
    winreg,
)

# 📌 レジストリからの一覧取得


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


