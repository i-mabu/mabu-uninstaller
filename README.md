# Mabu Uninstaller

[English](README.md) | [日本語](README.ja.md)

<img src="assets/mabu-uninstaller.png" width="96" alt="Mabu Uninstaller icon">

A Windows tool for removing installed apps and cleaning up their
leftovers. Uninstall from a compact three-column list, then sweep up
the folders, settings, startup entries, and scheduled tasks left behind.

![Main window](docs/screenshot.png)

## Features

- **App list**: Uninstall information from both HKLM / HKCU and
  64-bit / 32-bit registry views, shown in three columns (name, size,
  install date) with icons. Recently installed programs are highlighted
  in orange. Type in the list to search; click a column to sort.
- **Microsoft Store apps**: "View > Microsoft Store apps" (`Ctrl+Tab`)
  switches to listing and removing Appx / MSIX packages.
- **Uninstall**: MSI `/I` is automatically rewritten to `/X` (remove).
  Silent execution can be chosen for supported apps. A leftover scan
  opens automatically when the uninstaller finishes.
- **Bulk uninstall / bulk force-remove**: Select multiple entries with
  Ctrl / Shift-click to remove them in sequence, or clean up leftovers
  for several apps at once.
- **Leftover scan**: Install directory, AppData (Roaming / Local),
  ProgramData, publisher folders, Start menu and desktop shortcuts,
  Documents, registry settings keys, startup entries (Run / RunOnce keys
  and the Startup folder), and Task Scheduler tasks are listed as
  candidates with "high / medium" confidence.
- **Stop services and processes**: Before force-removing, Windows
  services and running processes belonging to the app are listed on a
  confirmation screen; services are stopped and deleted (with a `.reg`
  backup) and processes are terminated.
- **Restore point**: Create a system restore point before removal
  (enabled by default; requires administrator rights).
- **Explorer context menu**: Right-click an exe, shortcut, or folder in
  Explorer and choose "Remove with Mabu Uninstaller" (registered from
  the File menu; HKCU only, no administrator rights needed).
- **Removal history**: Uninstalls, leftover deletions, restore points,
  and more are recorded in `Documents\MabuUninstaller\history.jsonl`;
  search and export to CSV via "File > Removal history..." (`Ctrl+H`).
- **More**: Light / dark themes, export the list as CSV / JSON / HTML / text,
  toggle system components and updates, restart as administrator.

## Safety by design

- Files and folders are sent to the **Recycle Bin**, never permanently deleted.
- Before deleting registry keys, startup entries, or services, a `.reg`
  backup is created; before deleting tasks, an XML backup
  (stored in `Documents\MabuUninstaller\backups`).
- Protected locations such as the Windows folder and the root of
  Program Files are never offered as candidates.
- Services and processes are only stopped if their executable lives
  under the app's install directory. Same-named items elsewhere, system
  processes, and core services (RPC, Event Log, Windows Defender, etc.)
  are never touched. Built-in Microsoft tasks are also excluded.
- "Medium" confidence leftovers are unchecked by default. Review their
  contents before selecting them.

## Usage

### Standalone executable

Download the installer `MabuUninstaller-Setup-0.13.0.exe` (recommended)
or the standalone `MabuUninstaller.exe` from [Releases](https://github.com/i-mabu/mabu-uninstaller/releases)
and run it. The installer defaults to a per-user install without
administrator rights, and can optionally add a Start menu entry and the
Explorer context-menu integration. Neither binary is code-signed, so
SmartScreen may warn on first launch ("More info > Run anyway").

### From source

Windows 10 / 11 and Python 3.11 or later are required.

1. Double-click `run_windows.bat` (the first run sets up a virtual
   environment and dependencies).
2. Select a program and double-click, press Enter, or right-click >
   Uninstall.
3. In the leftover scan that follows, check what you want to clean up
   and run it.

To build the standalone executable yourself, run `build_windows.bat`
to produce `dist\MabuUninstaller.exe`. For the installer, install
Inno Setup 6 and run `build_installer.bat` to produce
`dist\MabuUninstaller-Setup-0.13.0.exe` (script:
`installer/MabuUninstaller.iss`). Builds use Python 3.12 +
PySide6-Essentials 6.6.3.1 + PyInstaller (newer Qt depends on the
Windows `icuuc.dll`, hence the pin).

To see the UI with sample data (demo mode):

```bat
.venv\Scripts\python.exe main.py --demo
```

You can also export the list without opening the GUI (nothing is removed):

```bat
MabuUninstaller.exe --export-list installed-apps.json
MabuUninstaller.exe --export-list store-apps.csv --store
```

## Notes

- Microsoft Store app sizes are measured from their folders, so items
  that cannot be read due to permissions show "-". Frameworks and
  non-removable system packages are hidden unless "Show system
  components" is enabled.
- Restore points can only be created once every 24 hours due to a
  Windows limitation; if one already exists, creation is skipped.
- For apps whose uninstaller keeps running in the background,
  completion may be detected early. In that case, wait a moment and
  use "Reload".
- If you move the exe or folder after registering the context menu, it
  will no longer launch; re-check the option to fix it. On Windows 11
  it appears under "Show more options".

## Development

```bat
python -m unittest discover tests
```

The icon is original artwork, bundled as `assets/mabu-uninstaller.ico`
(16-256 px) and `assets/mabu-uninstaller.png`.
To redraw it, run `tools/make_icon.py` (requires Pillow).

## License

[MIT License](LICENSE)
