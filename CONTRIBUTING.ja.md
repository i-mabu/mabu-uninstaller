# Contributing

[English](CONTRIBUTING.md) | [日本語](CONTRIBUTING.ja.md)

バグ報告と改善提案を歓迎します。

## 開発

- Windows 10 / 11、Python 3.11 以上（exe ビルドは 3.12 推奨）
- セットアップ: `run_windows.bat` を実行するか、仮想環境を作って
  `pip install -r requirements.txt`
- テスト: `python -m unittest discover tests`
- デモ表示: `python main.py --demo`

## お願い

- 削除系の変更は、安全側の判定（保護対象を候補に出さない、
  確認画面を挟む、バックアップを作る）を弱めないでください。
- Issue や Pull Request に、個人情報・トークン・実在のパスを
  含めないでください。ログは必要な部分だけを伏せて貼ってください。
- コメント見出しは絵文字付き1行形式（例: `# 📌 ○○`）、
  コメント本文は日本語でお願いします。

## バージョン管理

- Semantic Versioningに従う。タグはGPG署名付きで、`vX.Y.Z`形式のみを使う。
- 変更は `CHANGELOG.md` の `## [Unreleased]` へ記録し、リリース時に
  その節を `## [X.Y.Z] - YYYY-MM-DD` へ改める。
- バージョン表記（パッケージ定義、README、表示箇所、テスト）は
  タグと同時に揃える。表記が古いままタグを打たない。
- Releaseはタグpushを起点に `.github/workflows/release.yml` が作成し、
  タグと版表記の一致とCHANGELOG該当節の存在を検証する。Release本文は
  該当節の転記とし、本番反映・実機確認の状態を明記する。
