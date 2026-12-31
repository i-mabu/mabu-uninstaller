# Changelog

## [Unreleased]

- 構成最適化: 巨大化した `core.py`（約83KB）を `core_common` / `core_apps` / `core_leftovers` / `core_processes` / `core_startup` / `core_system` / `core_history` / `core_store` へ分割し、`core.py` は従来の名前を再公開するファサードにした。あわせて `app.py`（約98KB）からテーマ・補助・実行スレッド・ダイアログ群とメインウィンドウの操作メソッド群（ミックスイン）を `app_*` モジュールへ分けた。動作は変えず、テスト54件通過とMainWindowのメソッド54件の一致を確認した。版表記の正本は `core_common.APP_VERSION` へ移し、CIのタグ照合も追随させた。

- CONTRIBUTING・SECURITYを日本語正本化し（日本語 `*.md`／英語 `*.en.md`）、言語切替リンクと参照を更新した。

- 文書: 日本語READMEを正本の `README.md` とし、英語READMEを `README.en.md` へ移して、言語切替リンクと参照を更新した。

- DependabotにPySide6-Essentials / shiboken6のignoreを
  追加した。新しいQtのWindows icuuc.dll依存を避けるため
  6.6.3.1へ意図的に固定しており、固定を外す判断が出るまで
  6.6.3.2以上の更新提案を止める。あわせてCIのtestジョブを
  仮想環境へ隔離し、Windowsのコンソール文字コードで
  日本語出力が落ちないようUTF-8化した

- 依存関係の不安定化を防ぐ機構をそろえた（PyInstallerを `requirements-build.txt` へ分離して固定、`requirements.lock.txt`・ロック一致検査・CI依存監査 `pip-audit`、Dependabotのminor/patchグループ化・major分離、更新・戻し手順の文書化）

- 参考プロジェクト比較による改善（#1）: 一覧のJSON書き出し、プロパティへのサイレント用コマンド表示、GUIを開かない `--export-list` CLIを追加し、バージョンを0.13.0へ更新

- イシューフォーム・PRテンプレートの表記を英日併記の統一形へそろえた。あわせて空イシューを無効化した（リポジトリ固有項目は保持）

- イシュー・プルリクエスト運用を全リポジトリ共通の形へ統一した（小さい話題ごとにイシューを一つ作成し、節目ごとにメモコメントを残す。イシューテンプレート3種、PRテンプレート、ラベル体系、CONTRIBUTINGの明記）。

- バージョン管理を全リポジトリ共通の形へ統一した（SemVer、GPG署名タグ `vX.Y.Z`、CHANGELOGの `[Unreleased]` 運用、タグ起点のReleaseワークフローでのタグ・版表記一致検証）。

- CI: Python 3.11/3.12のテストマトリクス、テスト0件ガード、秘密スキャン、タグとバージョン・CHANGELOG節の一致検証、成果物欠落時のエラー化、PRのみキャンセルを追加。

- Documentation: added English and Japanese READMEs (README.md / README.ja.md) and bilingual CONTRIBUTING / SECURITY docs.

## 0.12.0

最初の公開版。

- インストール済みアプリ（HKLM / HKCU、64bit / 32bit）と
  Microsoft Store アプリの一覧表示・検索・並び替え
- アンインストール実行（MSI の `/I` → `/X` 自動変換、サイレント実行）
- 一括アンインストールと一括強制削除
- 残骸スキャン（インストール先、AppData、ProgramData、ショートカット、
  レジストリ、スタートアップ登録、タスクスケジューラ）
- 強制削除前の Windows サービス停止・削除とプロセス終了
  （いずれも確認画面付き、サービス登録は .reg バックアップ付き）
- 削除前のシステム復元ポイント作成
- エクスプローラーの右クリックメニュー連携
  （「Mabu Uninstallerで削除」「強制削除（残骸スキャン）」）
- 削除履歴の記録と確認画面（検索・CSV書き出し）
- ライト / ダーク配色、自作アイコン、単体 exe ビルド対応
- Inno Setup インストーラー（ユーザー単位インストール、
  右クリックメニュー連携の追加を選択可能）
