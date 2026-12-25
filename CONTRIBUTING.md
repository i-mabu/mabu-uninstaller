# Contributing

[English](CONTRIBUTING.md) | [日本語](CONTRIBUTING.ja.md)

Bug reports and improvement suggestions are welcome.

## Development

- Windows 10 / 11, Python 3.11 or later (3.12 recommended for exe builds)
- Setup: run `run_windows.bat`, or create a virtual environment and
  `pip install -r requirements.txt`
- Tests: `python -m unittest discover tests`
- Demo mode: `python main.py --demo`

## Please note

- Changes to removal logic must not weaken the safety checks (never
  offering protected locations as candidates, confirmation screens,
  creating backups).
- Do not include personal information, tokens, or real paths in issues
  or pull requests. Paste only the necessary parts of logs, redacted.
- Comment headings use the one-line emoji format (for example
  `# 📌 ○○`), and comment bodies are written in Japanese.

## Versioning

- Semantic Versioning. Tags are GPG-signed and named `vX.Y.Z` only.
- Record changes under `## [Unreleased]` in `CHANGELOG.md`; on release,
  rename that section to `## [X.Y.Z] - YYYY-MM-DD`.
- Keep every version mention (package definition, README, in-app display,
  tests) in sync with the tag. Never tag a version whose mentions are stale.
- Releases are created from the tag by `.github/workflows/release.yml`,
  which verifies that the tag matches the version definition and that the
  CHANGELOG section exists. Release notes come from that section and state
  whether the version is deployed / verified on real devices.
