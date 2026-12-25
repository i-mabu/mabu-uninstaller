# Security Policy

[English](SECURITY.md) | [日本語](SECURITY.ja.md)

## Reporting a vulnerability

If you find a vulnerability, please report it via GitHub's Private
Vulnerability Reporting (Security tab) instead of a public issue.

## Built-in safeguards

- Files and folders are moved to the Recycle Bin, not permanently deleted.
- Before deleting registry keys, startup entries, or services, a `.reg`
  backup is created; before deleting tasks, an XML backup.
- Protected locations such as the Windows folder and the root of
  Program Files are never offered as leftover candidates.
- Services and processes are only stopped if their executable lives
  under the app's install directory. System processes and core services
  are excluded via a protection list.
- The Explorer context-menu integration registers under HKCU only and
  does not require administrator rights.
