# 🧪 core.py のテスト

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import core
from core import InstalledApp


class FormatTest(unittest.TestCase):
    def test_format_size(self):
        self.assertEqual(core.format_size(0), "-")
        self.assertEqual(core.format_size(512), "512 B")
        self.assertEqual(core.format_size(1536), "2 KB")
        self.assertEqual(core.format_size(5 * 1024 * 1024), "5.0 MB")

    def test_parse_install_date(self):
        self.assertEqual(core.parse_install_date("20261216"), "2026-12-16")
        self.assertEqual(core.parse_install_date("2026/12/16"), "2026-12-16")
        self.assertEqual(core.parse_install_date(""), "")
        self.assertEqual(core.parse_install_date("不明"), "")


class CommandTest(unittest.TestCase):
    def test_msi_install_becomes_uninstall(self):
        app = InstalledApp(
            name="Sample",
            uninstall_string="MsiExec.exe /I{12345678-1234-1234-1234-1234567890AB}",
        )
        command = core.prepare_uninstall_command(app)
        self.assertIn("/X{12345678", command)
        self.assertNotIn("/I{", command)

    def test_msi_quiet_adds_qn(self):
        app = InstalledApp(
            name="Sample",
            uninstall_string="MsiExec.exe /X{12345678-1234-1234-1234-1234567890AB}",
        )
        command = core.prepare_uninstall_command(app, quiet=True)
        self.assertIn("/qn", command)

    def test_quiet_string_preferred(self):
        app = InstalledApp(
            name="Sample",
            uninstall_string=r'"C:\Apps\Sample\uninstall.exe"',
            quiet_uninstall_string=r'"C:\Apps\Sample\uninstall.exe" /S',
        )
        self.assertTrue(
            core.prepare_uninstall_command(app, quiet=True).endswith("/S")
        )
        self.assertFalse(
            core.prepare_uninstall_command(app, quiet=False).endswith("/S")
        )

    def test_clean_path_value(self):
        self.assertEqual(
            core.clean_path_value(r'"C:\Apps\Sample\app.exe",0'),
            r"C:\Apps\Sample\app.exe",
        )


class AppFromValuesTest(unittest.TestCase):
    def test_builds_app(self):
        app = core.app_from_values(
            {
                "DisplayName": "Sample App",
                "Publisher": "Sample Inc.",
                "DisplayVersion": "1.2.3",
                "EstimatedSize": 2048,
                "InstallDate": "20261201",
                "UninstallString": r'"C:\Apps\Sample\uninstall.exe"',
            },
            "HKLM",
            "SampleApp",
            64,
        )
        self.assertIsNotNone(app)
        self.assertEqual(app.name, "Sample App")
        self.assertEqual(app.install_date, "2026-12-01")
        self.assertEqual(app.size_bytes, 2048 * 1024)
        self.assertIn("HKLM", app.registry_path)

    def test_no_name_returns_none(self):
        self.assertIsNone(core.app_from_values({}, "HKLM", "X", 64))


class LeftoverScanTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = self.tmp.name
        self.roots = {}
        for key in (
            "roaming", "local", "programdata", "documents",
            "start_menu", "start_menu_common", "desktop", "desktop_common",
        ):
            path = os.path.join(base, key)
            os.makedirs(path)
            self.roots[key] = path
        # 💡 残骸らしいものを作る
        os.makedirs(os.path.join(self.roots["roaming"], "SampleApp"))
        with open(
            os.path.join(self.roots["roaming"], "SampleApp", "config.json"),
            "w",
        ) as handle:
            handle.write("{}")
        os.makedirs(os.path.join(self.roots["local"], "Sample Inc", "SampleApp"))
        os.makedirs(os.path.join(self.roots["documents"], "SampleApp"))
        os.makedirs(os.path.join(self.roots["roaming"], "OtherApp"))
        with open(
            os.path.join(self.roots["desktop"], "SampleApp.lnk"), "w"
        ) as handle:
            handle.write("shortcut")
        self.app = InstalledApp(
            name="SampleApp",
            publisher="Sample Inc",
            install_location=os.path.join(base, "install"),
        )
        os.makedirs(self.app.install_location)

    def tearDown(self):
        self.tmp.cleanup()

    def test_scan_finds_leftovers(self):
        items = core.scan_leftovers(
            self.app, roots=self.roots, include_registry=False
        )
        paths = [item.path for item in items]
        self.assertTrue(any(p.endswith("install") for p in paths))
        self.assertTrue(
            any(os.path.join("roaming", "SampleApp") in p for p in paths)
        )
        self.assertTrue(
            any(os.path.join("Sample Inc", "SampleApp") in p for p in paths)
        )
        self.assertTrue(any(p.endswith("SampleApp.lnk") for p in paths))
        self.assertFalse(any("OtherApp" in p for p in paths))

    def test_documents_not_checked_by_default(self):
        items = core.scan_leftovers(
            self.app, roots=self.roots, include_registry=False
        )
        documents_item = next(
            item for item in items if "documents" in item.path
        )
        self.assertFalse(documents_item.checked)
        self.assertEqual(documents_item.confidence, "medium")

    def test_high_confidence_checked_by_default(self):
        items = core.scan_leftovers(
            self.app, roots=self.roots, include_registry=False
        )
        install_item = next(
            item for item in items if item.path.endswith("install")
        )
        self.assertTrue(install_item.checked)


class ProtectedPathTest(unittest.TestCase):
    def test_protected(self):
        env = {
            "SystemRoot": r"C:\Windows",
            "ProgramFiles": r"C:\Program Files",
            "USERPROFILE": r"C:\Users\user",
            "APPDATA": r"C:\Users\user\AppData\Roaming",
        }
        self.assertTrue(core.is_protected(r"C:\Windows", env))
        self.assertTrue(core.is_protected(r"C:\Windows\System32", env))
        self.assertTrue(core.is_protected(r"C:\Program Files", env))
        self.assertTrue(core.is_protected("C:\\", env))
        self.assertFalse(
            core.is_protected(r"C:\Program Files\SampleApp", env)
        )
        self.assertFalse(
            core.is_protected(
                r"C:\Users\user\AppData\Roaming\SampleApp", env
            )
        )


class ExportTest(unittest.TestCase):
    def test_exports(self):
        apps = core.demo_apps()
        csv_text = core.export_apps(apps, "csv")
        self.assertIn("アプリ名", csv_text)
        self.assertIn("MabuSnip", csv_text)
        html_text = core.export_apps(apps, "html")
        self.assertIn("<table", html_text)
        txt_text = core.export_apps(apps, "txt")
        self.assertIn("インストール済みアプリ一覧", txt_text)

    def test_export_json(self):
        import json

        apps = core.demo_apps()[:1]
        data = json.loads(core.export_apps(apps, "json"))
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["apps"][0]["name"], apps[0].name)
        self.assertIn("uninstall_command", data["apps"][0])
        self.assertIn("quiet_uninstall_command", data["apps"][0])


class NormalizeTest(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(
            core.normalize_name("Sample App 1.2.3 (64-bit)"),
            "sample app bit",
        )
        self.assertIn("sample", core.distinctive_tokens("Sample App"))
        self.assertNotIn("windows", core.distinctive_tokens("Windows App"))


class FindAppProcessesTest(unittest.TestCase):
    def setUp(self):
        self.env = {
            "SystemRoot": r"C:\Windows",
            "ProgramFiles": r"C:\Program Files",
            "USERPROFILE": r"C:\Users\user",
            "APPDATA": r"C:\Users\user\AppData\Roaming",
        }
        self.app = InstalledApp(
            name="SampleApp",
            install_location=r"C:\Program Files\SampleApp",
            display_icon=r"C:\Program Files\SampleApp\sample.exe,0",
        )
        self.processes = [
            core.RunningProcess(100, "sample.exe",
                                r"C:\Program Files\SampleApp\sample.exe"),
            core.RunningProcess(101, "helper.exe",
                                r"C:\Program Files\SampleApp\bin\helper.exe"),
            # 💡 似た名前の別フォルダは拾わない
            core.RunningProcess(102, "sample.exe",
                                r"C:\Program Files\SampleApp2\sample.exe"),
            # 💡 同名でも場所が違えば拾わない
            core.RunningProcess(103, "sample.exe",
                                r"C:\Users\user\Downloads\sample.exe"),
            # 💡 システムプロセスは拾わない
            core.RunningProcess(104, "explorer.exe",
                                r"C:\Program Files\SampleApp\explorer.exe"),
            core.RunningProcess(105, "svchost.exe",
                                r"C:\Windows\System32\svchost.exe"),
            # 📁 パス不明は拾わない
            core.RunningProcess(106, "sample.exe", ""),
        ]

    def test_finds_only_app_processes(self):
        found = core.find_app_processes(
            self.app, processes=self.processes, own_pid=999, env=self.env
        )
        self.assertEqual([p.pid for p in found], [101, 100])

    def test_excludes_own_pid(self):
        found = core.find_app_processes(
            self.app, processes=self.processes, own_pid=100, env=self.env
        )
        self.assertEqual([p.pid for p in found], [101])

    def test_icon_match_without_install_location(self):
        app = InstalledApp(
            name="SampleApp",
            display_icon=r"D:\Tools\sample.exe,0",
        )
        processes = [
            core.RunningProcess(200, "sample.exe", r"D:\Tools\sample.exe"),
            core.RunningProcess(201, "other.exe", r"D:\Tools\other.exe"),
        ]
        found = core.find_app_processes(
            app, processes=processes, own_pid=999, env=self.env
        )
        self.assertEqual([p.pid for p in found], [200])

    def test_protected_install_location_matches_nothing(self):
        app = InstalledApp(
            name="Bad",
            install_location=r"C:\Program Files",
        )
        processes = [
            core.RunningProcess(300, "x.exe", r"C:\Program Files\X\x.exe"),
        ]
        found = core.find_app_processes(
            app, processes=processes, own_pid=999, env=self.env
        )
        self.assertEqual(found, [])


class StoreAppsTest(unittest.TestCase):
    def packages(self):
        return [
            {
                "Name": "Microsoft.WindowsCalculator",
                "PackageFullName": "Microsoft.WindowsCalculator_11.0_x64__8wekyb3d8bbwe",
                "PackageFamilyName": "Microsoft.WindowsCalculator_8wekyb3d8bbwe",
                "Publisher": "CN=Microsoft Corporation, O=Microsoft Corporation",
                "Version": "11.0",
                "InstallLocation": r"C:\Program Files\WindowsApps\Microsoft.WindowsCalculator_11.0_x64__8wekyb3d8bbwe",
                "IsFramework": False,
                "IsResourcePackage": False,
                "NonRemovable": False,
                "SignatureKind": "Store",
                "DisplayName": "電卓",
            },
            {
                "Name": "Microsoft.NET.Native.Framework.2.2",
                "PackageFullName": "Microsoft.NET.Native.Framework.2.2_2.2_x64__8wekyb3d8bbwe",
                "PackageFamilyName": "Microsoft.NET.Native.Framework.2.2_8wekyb3d8bbwe",
                "Publisher": "CN=Microsoft Corporation",
                "Version": "2.2",
                "InstallLocation": "",
                "IsFramework": True,
                "IsResourcePackage": False,
                "NonRemovable": False,
                "SignatureKind": "Store",
                "DisplayName": None,
            },
            {
                "Name": "Microsoft.Windows.ShellExperienceHost",
                "PackageFullName": "Microsoft.Windows.ShellExperienceHost_1.0_x64__cw5n1h2txyewy",
                "PackageFamilyName": "Microsoft.Windows.ShellExperienceHost_cw5n1h2txyewy",
                "Publisher": "CN=Microsoft Windows",
                "Version": "1.0",
                "InstallLocation": "",
                "IsFramework": False,
                "IsResourcePackage": False,
                "NonRemovable": True,
                "SignatureKind": "System",
                "DisplayName": None,
            },
            {
                "Name": "SpotifyAB.SpotifyMusic",
                "PackageFullName": "SpotifyAB.SpotifyMusic_1.240_x86__zpdnekdrzrea0",
                "PackageFamilyName": "SpotifyAB.SpotifyMusic_zpdnekdrzrea0",
                "Publisher": "CN=Spotify AB",
                "Version": "1.240",
                "InstallLocation": "",
                "IsFramework": False,
                "IsResourcePackage": False,
                "NonRemovable": False,
                "SignatureKind": "Store",
                "DisplayName": None,
            },
        ]

    def test_parse_filters_system(self):
        apps = core.parse_store_packages(self.packages())
        names = [app.name for app in apps]
        self.assertEqual(names, ["Spotify Music", "電卓"])
        calc = next(app for app in apps if app.name == "電卓")
        self.assertEqual(calc.publisher, "Microsoft Corporation")
        self.assertTrue(calc.is_store)
        self.assertFalse(calc.no_remove)

    def test_parse_include_system(self):
        apps = core.parse_store_packages(
            self.packages(), include_system=True
        )
        self.assertEqual(len(apps), 4)
        shell = next(app for app in apps if "Shell" in app.package_full_name)
        self.assertTrue(shell.no_remove)

    def test_prettify(self):
        self.assertEqual(
            core.prettify_package_name("Microsoft.WindowsCalculator"),
            "Windows Calculator",
        )
        self.assertEqual(
            core.prettify_package_name("5319275A.WhatsAppDesktop"),
            "Whats App Desktop",
        )

    def test_store_uninstall_command(self):
        app = core.parse_store_packages(self.packages())[0]
        command = core.prepare_uninstall_command(app)
        self.assertIn("Remove-AppxPackage", command)
        self.assertIn(app.package_full_name, command)

    def test_store_command_injection_guard(self):
        app = InstalledApp(
            name="Bad",
            is_store=True,
            package_full_name="x'; Remove-Item C:\\ -Recurse; '",
        )
        self.assertEqual(core.prepare_uninstall_command(app), "")

    def test_store_leftover_packages_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            local = os.path.join(tmp, "Local")
            family = "Microsoft.WindowsCalculator_8wekyb3d8bbwe"
            packages_dir = os.path.join(local, "Packages", family)
            os.makedirs(packages_dir)
            roots = {
                "roaming": os.path.join(tmp, "Roaming"),
                "local": local,
                "programdata": os.path.join(tmp, "ProgramData"),
                "documents": os.path.join(tmp, "Documents"),
                "start_menu": "",
                "start_menu_common": "",
                "desktop": "",
                "desktop_common": "",
            }
            for path in roots.values():
                if path:
                    os.makedirs(path, exist_ok=True)
            app = InstalledApp(
                name="電卓",
                is_store=True,
                package_family_name=family,
            )
            items = core.scan_leftovers(
                app, roots=roots, include_registry=False
            )
            self.assertTrue(
                any(item.path == packages_dir for item in items)
            )
            item = next(i for i in items if i.path == packages_dir)
            self.assertEqual(item.confidence, "high")
            self.assertTrue(item.checked)


class ServicesTest(unittest.TestCase):
    def setUp(self):
        self.env = {
            "SystemRoot": r"C:\Windows",
            "ProgramFiles": r"C:\Program Files",
            "USERPROFILE": r"C:\Users\user",
            "APPDATA": r"C:\Users\user\AppData\Roaming",
        }
        self.app = InstalledApp(
            name="SampleApp",
            install_location=r"C:\Program Files\SampleApp",
        )
        self.services = [
            core.WindowsService(
                "SampleService", "Sample Service",
                r"C:\Program Files\SampleApp\service.exe",
            ),
            core.WindowsService(
                "SampleHosted", "Sample Hosted",
                r"C:\Windows\System32\svchost.exe",
                service_dll=r"C:\Program Files\SampleApp\hosted.dll",
            ),
            core.WindowsService(
                "OtherService", "Other",
                r"C:\Program Files\OtherApp\service.exe",
            ),
            core.WindowsService(
                "SampleApp2Service", "Similar",
                r"C:\Program Files\SampleApp2\service.exe",
            ),
            core.WindowsService(
                "Spooler", "Print Spooler",
                r"C:\Program Files\SampleApp\spoolsv.exe",
            ),
        ]

    def test_find_app_services(self):
        found = core.find_app_services(
            self.app, services=self.services, env=self.env
        )
        self.assertEqual(
            [s.name for s in found], ["SampleHosted", "SampleService"]
        )

    def test_parse_image_path(self):
        self.assertEqual(
            core.parse_service_image_path(
                r'"C:\Program Files\Sample App\svc.exe" -service'
            ),
            r"C:\Program Files\Sample App\svc.exe",
        )
        self.assertEqual(
            core.parse_service_image_path(
                r"C:\Program Files\SampleApp\svc.exe /arg"
            ),
            r"C:\Program Files\SampleApp\svc.exe",
        )
        self.assertEqual(
            core.parse_service_image_path(
                r"\??\C:\Program Files\SampleApp\driver.sys"
            ),
            r"C:\Program Files\SampleApp\driver.sys",
        )

    def test_parse_sc_query(self):
        text = (
            "SERVICE_NAME: SampleService\n"
            "        TYPE               : 10  WIN32_OWN_PROCESS\n"
            "        STATE              : 4  RUNNING\n"
            "        PID                : 1234\n"
        )
        self.assertEqual(core.parse_sc_query(text), ("running", 1234))
        stopped = "        STATE              : 1  STOPPED\n"
        self.assertEqual(core.parse_sc_query(stopped), ("stopped", 0))

    def test_stop_and_delete_with_fake_runner(self):
        calls = []

        def runner(args):
            calls.append(args)
            if args[0] == "queryex":
                if any(c[0] == "stop" for c in calls):
                    return 0, "STATE : 1 STOPPED\nPID : 0\n"
                return 0, "STATE : 4 RUNNING\nPID : 999\n"
            return 0, ""

        service = core.WindowsService(
            "SampleService", "Sample Service",
            r"C:\Program Files\SampleApp\service.exe",
        )
        done, failures = core.stop_and_delete_services(
            [service], runner=runner, sleep=lambda _s: None
        )
        self.assertEqual([s.name for s in done], ["SampleService"])
        self.assertEqual(failures, [])
        self.assertIn(["stop", "SampleService"], calls)
        self.assertIn(["delete", "SampleService"], calls)

    def test_stop_and_delete_protected(self):
        service = core.WindowsService(
            "Spooler", "Print Spooler", r"C:\Windows\System32\spoolsv.exe"
        )
        done, failures = core.stop_and_delete_services(
            [service],
            runner=lambda args: (0, ""),
            sleep=lambda _s: None,
        )
        self.assertEqual(done, [])
        self.assertEqual(len(failures), 1)


class StartupLeftoversTest(unittest.TestCase):
    def setUp(self):
        self.env = {
            "SystemRoot": r"C:\Windows",
            "ProgramFiles": r"C:\Program Files",
            "USERPROFILE": r"C:\Users\user",
            "APPDATA": r"C:\Users\user\AppData\Roaming",
        }
        self.app = InstalledApp(
            name="SampleApp",
            install_location=r"C:\Program Files\SampleApp",
        )

    def test_startup_entry_confidence(self):
        run_key = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Run"
        entries = [
            core.StartupEntry(
                "HKCU", 64, run_key, "SampleApp",
                r'"C:\Program Files\SampleApp\sample.exe" -minimized',
            ),
            core.StartupEntry(
                "HKCU", 64, run_key, "OtherApp",
                r'"C:\Program Files\OtherApp\other.exe"',
            ),
            core.StartupEntry(
                "HKLM", 64, run_key, "SampleApp",
                r'"C:\Old\SampleApp\sample.exe"',
            ),
        ]
        confidences = [
            core._startup_entry_confidence(entry, self.app, self.env)
            for entry in entries
        ]
        self.assertEqual(confidences, ["high", None, "medium"])

    def test_task_belongs_to_app(self):
        tasks = [
            core.ScheduledTask(
                "SampleUpdate", "\\",
                r"C:\Program Files\SampleApp\updater.exe",
            ),
            core.ScheduledTask(
                "MicrosoftEdgeUpdate", "\\Microsoft\\",
                r"C:\Program Files\SampleApp\updater.exe",
            ),
            core.ScheduledTask(
                "OtherTask", "\\",
                r"C:\Program Files\OtherApp\updater.exe",
            ),
        ]
        result = [
            core._task_belongs_to_app(task, self.app, self.env)
            for task in tasks
        ]
        self.assertEqual(result, [True, False, False])

    def test_parse_scheduled_tasks(self):
        tasks = core.parse_scheduled_tasks(
            {
                "TaskName": "SampleUpdate",
                "TaskPath": "\\",
                "State": "Ready",
                "Execute": r"C:\Program Files\SampleApp\updater.exe",
                "Arguments": "/check",
            }
        )
        self.assertEqual(len(tasks), 1)
        self.assertEqual(tasks[0].name, "SampleUpdate")

    def test_delete_scheduled_task_fake_runner(self):
        calls = []

        def runner(args):
            calls.append(args)
            return 0, ""

        task = core.ScheduledTask("SampleUpdate", "\\", "x.exe")
        core.delete_scheduled_task(task, runner=runner)
        self.assertEqual(
            calls[-1],
            ["schtasks.exe", "/delete", "/tn", "\\SampleUpdate", "/f"],
        )

    def test_extract_lnk_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            lnk = os.path.join(tmp, "SampleApp.lnk")
            target = r"C:\Program Files\SampleApp\sample.exe"
            with open(lnk, "wb") as handle:
                handle.write(b"\x4c\x00\x00\x00" + target.encode("utf-16le"))
            self.assertEqual(core.extract_lnk_target(lnk), target)

    def test_scan_includes_startup_and_task(self):
        with tempfile.TemporaryDirectory() as tmp:
            roots = {}
            for key in (
                "roaming", "local", "programdata", "documents",
                "start_menu", "start_menu_common", "desktop",
                "desktop_common", "startup", "startup_common",
            ):
                path = os.path.join(tmp, key)
                os.makedirs(path)
                roots[key] = path
            lnk = os.path.join(roots["startup"], "SampleApp.lnk")
            target = r"C:\Program Files\SampleApp\sample.exe"
            with open(lnk, "wb") as handle:
                handle.write(target.encode("utf-16le"))
            entries = [
                core.StartupEntry(
                    "HKCU", 64,
                    r"SOFTWARE\Microsoft\Windows\CurrentVersion\Run",
                    "SampleApp",
                    r'"C:\Program Files\SampleApp\sample.exe"',
                )
            ]
            tasks = [
                core.ScheduledTask(
                    "SampleUpdate", "\\",
                    r"C:\Program Files\SampleApp\updater.exe",
                )
            ]
            items = core.scan_leftovers(
                self.app,
                roots=roots,
                include_registry=False,
                env=self.env,
                startup_entries=entries,
                scheduled_tasks=tasks,
            )
            kinds = sorted(item.kind for item in items)
            self.assertEqual(kinds, ["shortcut", "startup", "task"])
            self.assertTrue(all(item.checked for item in items))


class ContextMenuTest(unittest.TestCase):
    def setUp(self):
        self.env = {
            "SystemRoot": r"C:\Windows",
            "ProgramFiles": r"C:\Program Files",
            "USERPROFILE": r"C:\Users\user",
            "APPDATA": r"C:\Users\user\AppData\Roaming",
        }
        self.apps = [
            InstalledApp(
                name="SampleApp",
                install_location=r"C:\Program Files\SampleApp",
                display_icon=r"C:\Program Files\SampleApp\sample.exe,0",
            ),
            InstalledApp(
                name="SamplePlugin",
                install_location=r"C:\Program Files\SampleApp\Plugins\Plugin",
            ),
            InstalledApp(
                name="OtherApp",
                install_location=r"C:\Program Files\OtherApp",
            ),
        ]

    def test_context_menu_command(self):
        command = core.context_menu_command(
            [r"C:\Tools\Mabu Uninstaller\MabuUninstaller.exe"],
            "--uninstall-path",
        )
        self.assertEqual(
            command,
            r'"C:\Tools\Mabu Uninstaller\MabuUninstaller.exe" '
            r'--uninstall-path "%1"',
        )
        command = core.context_menu_command(
            [r"C:\Python\pythonw.exe", r"C:\Tools\mabu\main.py"],
            "--force-path",
        )
        self.assertEqual(
            command,
            r'"C:\Python\pythonw.exe" "C:\Tools\mabu\main.py" '
            r'--force-path "%1"',
        )

    def test_find_app_for_path(self):
        found = core.find_app_for_path(
            self.apps,
            r"C:\Program Files\SampleApp\sample.exe",
            env=self.env,
        )
        self.assertEqual(found.name, "SampleApp")
        found = core.find_app_for_path(
            self.apps, r"C:\Program Files\SampleApp", env=self.env
        )
        self.assertEqual(found.name, "SampleApp")
        # 🚀 より深いインストール先が優先される
        found = core.find_app_for_path(
            self.apps,
            r"C:\Program Files\SampleApp\Plugins\Plugin\plugin.exe",
            env=self.env,
        )
        self.assertEqual(found.name, "SamplePlugin")
        # 💡 似た名前の別フォルダは当たらない
        self.assertIsNone(
            core.find_app_for_path(
                self.apps,
                r"C:\Program Files\SampleApp2\sample.exe",
                env=self.env,
            )
        )

    def test_synthetic_app_for_path(self):
        app = core.synthetic_app_for_path(
            r"C:\Tools\PortableApp\portable.exe"
        )
        self.assertEqual(app.name, "PortableApp")
        self.assertEqual(app.install_location, r"C:\Tools\PortableApp")


class RestorePointTest(unittest.TestCase):
    def test_description_sanitized(self):
        description = core.restore_point_description("O'Brien\nApp")
        self.assertNotIn("'", description)
        self.assertNotIn("\n", description)
        self.assertIn("削除前", description)

    def test_command(self):
        command = core.restore_point_command("Mabu Uninstaller: X の削除前")
        self.assertEqual(command[0], "powershell.exe")
        self.assertIn("Checkpoint-Computer", command[-1])
        self.assertIn("MODIFY_SETTINGS", command[-1])

    def test_should_create(self):
        now = 1_700_000_000.0
        self.assertTrue(core.should_create_restore_point(0, now))
        self.assertFalse(
            core.should_create_restore_point(now - 3600, now)
        )
        self.assertTrue(
            core.should_create_restore_point(now - 25 * 3600, now)
        )

    def test_create_success_fake_runner(self):
        ok, message = core.create_restore_point(
            "SampleApp", runner=lambda args: (0, "")
        )
        self.assertTrue(ok)
        self.assertIn("SampleApp", message)

    def test_create_frequency_error(self):
        ok, message = core.create_restore_point(
            "SampleApp",
            runner=lambda args: (
                1,
                "A new system restore point cannot be created because "
                "one has already been created within the past 24 hours.",
            ),
        )
        self.assertFalse(ok)
        self.assertIn("24時間以内", message)

    def test_create_access_denied(self):
        ok, message = core.create_restore_point(
            "SampleApp",
            runner=lambda args: (1, "Access is denied."),
        )
        self.assertFalse(ok)
        self.assertIn("管理者", message)


class BatchUninstallTest(unittest.TestCase):
    def test_dedupe_apps(self):
        apps = [
            InstalledApp(name="A", registry_hive="HKLM", registry_key="A"),
            InstalledApp(name="A", registry_hive="HKLM", registry_key="A"),
            InstalledApp(name="B", registry_hive="HKLM", registry_key="B"),
        ]
        self.assertEqual(
            [app.name for app in core.dedupe_apps(apps)], ["A", "B"]
        )

    def test_prepare_batch_commands_quiet_fallback(self):
        apps = [
            InstalledApp(
                name="QuietApp",
                uninstall_string=r'"C:\QuietApp\uninstall.exe"',
                quiet_uninstall_string=r'"C:\QuietApp\uninstall.exe" /S',
                registry_hive="HKLM", registry_key="QuietApp",
            ),
            InstalledApp(
                name="NormalApp",
                uninstall_string=r'"C:\NormalApp\uninstall.exe"',
                registry_hive="HKLM", registry_key="NormalApp",
            ),
            InstalledApp(
                name="LockedApp",
                uninstall_string=r'"C:\LockedApp\uninstall.exe"',
                no_remove=True,
                registry_hive="HKLM", registry_key="LockedApp",
            ),
        ]
        plan = core.prepare_batch_commands(apps, quiet=True)
        self.assertEqual(
            [app.name for app, _command in plan],
            ["QuietApp", "NormalApp"],
        )
        self.assertIn("/S", plan[0][1])
        self.assertNotIn("/S", plan[1][1])

    def test_merge_leftover_items(self):
        lists = [
            [
                core.LeftoverItem(
                    kind="folder",
                    path=r"C:\Users\user\AppData\Roaming\Sample",
                    reason="a",
                    confidence="medium",
                )
            ],
            [
                core.LeftoverItem(
                    kind="folder",
                    path=r"c:\users\user\appdata\roaming\sample",
                    reason="b",
                    confidence="high",
                    checked=True,
                ),
                core.LeftoverItem(
                    kind="task",
                    path=r"\SampleUpdate",
                    reason="c",
                    confidence="high",
                    checked=True,
                ),
            ],
        ]
        merged = core.merge_leftover_items(lists)
        self.assertEqual(len(merged), 2)
        folder = [i for i in merged if i.kind == "folder"][0]
        self.assertEqual(folder.confidence, "high")


class BatchForceDeleteTest(unittest.TestCase):
    def test_dedupe_processes(self):
        processes = [
            core.RunningProcess(pid=100, name="a.exe"),
            core.RunningProcess(pid=100, name="a.exe"),
            core.RunningProcess(pid=200, name="b.exe"),
        ]
        self.assertEqual(
            [p.pid for p in core.dedupe_processes(processes)],
            [100, 200],
        )

    def test_dedupe_services(self):
        services = [
            core.WindowsService(name="SampleService"),
            core.WindowsService(name="sampleservice"),
            core.WindowsService(name="OtherService"),
        ]
        self.assertEqual(
            [s.name for s in core.dedupe_services(services)],
            ["SampleService", "OtherService"],
        )


class HistoryTest(unittest.TestCase):
    def test_append_and_load_newest_first(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "history.jsonl")
            core.append_history(
                "アンインストール", "AppA", "詳細", "成功", path=path
            )
            core.append_history(
                "残骸削除", "AppA", "フォルダ1件", "成功", path=path
            )
            entries = core.load_history(path=path)
            self.assertEqual(len(entries), 2)
            self.assertEqual(entries[0].action, "残骸削除")
            self.assertEqual(entries[1].app_name, "AppA")

    def test_load_skips_broken_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "history.jsonl")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("not json\n")
                handle.write(
                    '{"timestamp": "2026-12-16T12:00:00", '
                    '"action": "削除", "app_name": "X", '
                    '"detail": "", "result": "成功"}\n'
                )
            entries = core.load_history(path=path)
            self.assertEqual(len(entries), 1)
            self.assertEqual(entries[0].display_time, "2026-12-16 12:00:00")

    def test_clear_and_csv(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "history.jsonl")
            core.append_history("削除", "X", "詳細", "成功", path=path)
            entries = core.load_history(path=path)
            csv_text = core.history_to_csv(entries)
            self.assertIn("日時,操作,アプリ,詳細,結果", csv_text)
            self.assertIn("X", csv_text)
            core.clear_history(path=path)
            self.assertEqual(core.load_history(path=path), [])

    def test_missing_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "none.jsonl")
            self.assertEqual(core.load_history(path=path), [])


if __name__ == "__main__":
    unittest.main()
