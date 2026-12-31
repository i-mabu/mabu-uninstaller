# 📌 右クリック連携・復元ポイント・一括処理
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
    _norm_path,
    clean_path_value,
    is_protected,
    prepare_uninstall_command,
    winreg,
)
from core_processes import (
    RunningProcess,
    WindowsService,
)

# 📌 エクスプローラーの右クリックメニュー連携

# 🔐 登録先（HKCU 配下なので管理者権限不要）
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



# 💾 システムの復元ポイント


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



# 🚀 一括アンインストール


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


