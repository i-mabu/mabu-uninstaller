# 📌 スタートアップ登録とタスクスケジューラ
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
    _names_match,
    _norm_path,
    backup_registry_key,
    clean_path_value,
    is_protected,
    winreg,
)
from core_processes import (
    parse_service_image_path,
)

# 📌 スタートアップ登録とタスクスケジューラの検出・削除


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
    # 📁 UTF-16LE で埋め込まれたドライブパスを探す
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
    # 📁 名前が一致し、実行ファイルがすでに無いものは壊れた残骸として中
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
    # 📝 StartupApproved の記録も掃除する（無くてもよい）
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
    # 💡 Microsoft の標準タスクには触らない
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



