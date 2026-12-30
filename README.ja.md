# Mabu Uninstaller

[English](README.md) | [日本語](README.ja.md)

<img src="assets/mabu-uninstaller.png" width="96" alt="Mabu Uninstaller アイコン">

Windows 向けの、インストール済みアプリ削除＋残骸片付けツール。
コンパクトな3列一覧からアンインストールし、残ったフォルダ・設定・
スタートアップ登録・タスクまでまとめて片付けられます。

![メイン画面](docs/screenshot.png)

## できること

- **一覧表示**: HKLM / HKCU、64bit / 32bit 両方のアンインストール情報を
  プログラム名・サイズ・インストール日の3列で表示（アイコン付き）。
  最近入れたプログラムはオレンジ色で強調。一覧でそのまま文字を打つと
  検索でき、列クリックで並び替えもできます。
- **Microsoft Store アプリ**: 「表示 > Microsoft Storeアプリ」
  （Ctrl+Tab）で Appx / MSIX の一覧・削除に切り替えられます。
- **アンインストール**: MSI の `/I` は自動で `/X`（削除）に置き換え。
  対応アプリはサイレント実行も選べます。終了後に残骸スキャンを自動で開きます。
- **一括アンインストール / 一括強制削除**: Ctrl / Shift クリックで
  複数選択し、順番に削除したり、残骸をまとめて掃除したりできます。
- **残骸スキャン**: インストール先、AppData (Roaming / Local)、
  ProgramData、発行元フォルダ内、スタートメニューとデスクトップの
  ショートカット、ドキュメント、レジストリ設定キー、スタートアップ登録
  （Run / RunOnce キーとスタートアップフォルダ）、タスクスケジューラの
  タスクを、確信度「高 / 中」付きで候補表示します。
- **サービス・プロセス停止**: 強制削除の前に、アプリに属する
  Windows サービスと実行中プロセスを確認画面で一覧表示し、
  サービスは停止・削除（.reg バックアップ付き）、プロセスは終了します。
- **復元ポイント**: 削除前にシステムの復元ポイントを作成できます
  （既定で有効、要管理者権限）。
- **右クリックメニュー連携**: エクスプローラーで exe・ショートカット・
  フォルダを右クリックして「Mabu Uninstallerで削除」できます
  （「ファイル」メニューから登録、HKCU のみで管理者権限不要）。
- **削除履歴**: アンインストール・残骸削除・復元ポイントなどを
  `ドキュメント\MabuUninstaller\history.jsonl` に記録し、
  「ファイル > 削除履歴…」（Ctrl+H）で検索・CSV書き出しできます。
- **その他**: ライト / ダーク配色、一覧の CSV / JSON / HTML / テキスト書き出し、
  システムコンポーネント・更新プログラムの表示切替、管理者で再起動。

## 安全側の設計

- ファイル・フォルダは完全削除せず**ゴミ箱へ**送ります。
- レジストリ・スタートアップ登録・サービスの削除前には `.reg`
  バックアップ、タスク削除前には XML バックアップを作ります
  （保存先は `ドキュメント\MabuUninstaller\backups`）。
- Windows フォルダや Program Files 直下などの保護対象は候補に出しません。
- サービス・プロセスの停止対象は、実行ファイルがインストール先
  フォルダ配下にあるものだけです。同名でも別の場所のもの、
  システムプロセス、中核サービス（RPC、Event Log、Windows Defender など）
  には触りません。Microsoft の標準タスクも除外します。
- 確信度「中」の残骸は初期チェックなしです。中身を確認してから
  選んでください。

## 使い方

### 単体 exe

[Releases](https://github.com/i-mabu/mabu-uninstaller/releases) からインストーラー
`MabuUninstaller-Setup-0.13.0.exe`（推奨）または単体
`MabuUninstaller.exe` をダウンロードして実行してください。
インストーラーは既定で管理者権限なしのユーザー単位インストールで、
スタートメニュー登録と、右クリックメニュー連携の追加を選べます。
どちらも未署名のため、初回起動時に SmartScreen の警告が
出る場合があります（「詳細情報 > 実行」で起動できます）。

### ソースから

Windows 10 / 11、Python 3.11 以上が必要です。

1. `run_windows.bat` をダブルクリック
   （初回は仮想環境と依存のセットアップが走ります）
2. 一覧からプログラムを選んでダブルクリック、Enter キー、または
   右クリック > アンインストール
3. 終了後の残骸スキャンで、片付けたいものにチェックして実行

単体 exe を自分で作る場合は `build_windows.bat` を実行すると
`dist\MabuUninstaller.exe` ができます。インストーラーは
Inno Setup 6 を入れたうえで `build_installer.bat` を実行すると
`dist\MabuUninstaller-Setup-0.13.0.exe` ができます
（スクリプトは `installer/MabuUninstaller.iss`）。ビルドは Python 3.12 +
PySide6-Essentials 6.6.3.1 + PyInstaller を使います
（新しい Qt は Windows の `icuuc.dll` に依存するため固定しています）。

デモ表示（サンプルデータ）で画面だけ見たい場合は:

```bat
.venv\Scripts\python.exe main.py --demo
```

GUIを開かずに一覧だけ書き出すこともできます（削除は行いません）:

```bat
MabuUninstaller.exe --export-list installed-apps.json
MabuUninstaller.exe --export-list store-apps.csv --store
```

## 注意

- Microsoft Store アプリのサイズはフォルダから測るため、権限で
  読めないものは「-」表示になります。フレームワークや削除不可の
  システムパッケージは「システムコンポーネントも表示」を入れない限り
  出ません。
- 復元ポイントは Windows の制限で24時間に1回しか作れません。
  作成済みの場合は作り直しを省略します。
- アンインストーラーがバックグラウンドで続行するタイプのアプリでは、
  終了判定が早まることがあります。その場合は少し待って
  「再読み込み」してください。
- 右クリックメニューを登録した後に exe やフォルダを移動すると
  起動できなくなるため、チェックを入れ直してください。
  Windows 11 では「その他のオプションを表示」の中に出ます。

## 開発

```bat
python -m unittest discover tests
```

アイコンは自作で、`assets/mabu-uninstaller.ico`（16〜256px入り）と
`assets/mabu-uninstaller.png` を同梱しています。
描き直す場合は `tools/make_icon.py`（要 Pillow）を実行してください。

## ライセンス

[MIT License](LICENSE)
