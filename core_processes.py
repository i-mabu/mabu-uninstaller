# 🧹 実行中プロセスとWindowsサービス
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
    _norm_path,
    backup_registry_key,
    clean_path_value,
    is_protected,
    winreg,
)

# 🧹 実行中プロセスの検出と終了（強制削除用）


@dataclass
class RunningProcess:
    """実行中プロセス1件。"""

    pid: int
    name: str
    exe_path: str = ""


# 🧹 絶対に終了させないシステムプロセス
_PROTECTED_PROCESS_NAMES = {
    "system", "registry", "smss.exe", "csrss.exe", "wininit.exe",
    "winlogon.exe", "services.exe", "lsass.exe", "svchost.exe",
    "dwm.exe", "explorer.exe", "taskhostw.exe", "conhost.exe",
    "fontdrvhost.exe", "sihost.exe", "ctfmon.exe", "spoolsv.exe",
    "searchindexer.exe", "securityhealthservice.exe", "msmpeng.exe",
    "mabuuninstaller.exe",
}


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



# 🧹 Windowsサービスの検出・停止・削除（強制削除用）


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


# 💡 絶対に止めない・消さない中核サービス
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

        # 💾 削除前にバックアップ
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

        # 🧹 停止（すでに止まっていればそのまま）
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

        # 💡 削除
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



