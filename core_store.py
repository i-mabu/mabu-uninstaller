# 📌 Microsoft Storeアプリとデモ用データ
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
)

# 📌 Microsoft Store アプリ（Appx / MSIX）の一覧取得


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
    # 💡 同名パッケージ（アーキテクチャ違い等）はバージョンが新しい方を残す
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



# 🧪 デモ用データ（Windows 以外や画面確認用）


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
