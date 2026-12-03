# ff_tkinter_app

動画を撮影・選択して疲労分析API v2へ送り、利用者ごとの測定履歴と基準表情を確認するWindows向けクライアントです。

- 起動時に利用者一覧を取得します。画面上部で利用者を選ぶと、送信や履歴取得ができます。サーバで利用者を追加した場合や接続に失敗した場合は「一覧を更新」を使います。
- 「撮影して送信（10秒）」は、最初のフレームを取得した時刻を撮影日時に使います。撮影と保存を終え、カメラを解放してから送信します。
- 「ファイルを選ぶ」と「サンプル動画を送信」は、動画の撮影日時を時差付きで入力してから送信します。入力例は `2026-12-03T09:00:00+09:00` です。ファイル選択や日時入力をキャンセルすると、送信しません。
- 「履歴を開く」は、選んだ利用者の測定を撮影日時の新しい順に別ウィンドウで表示します。最初に最新の測定を選択します。基準にしたい測定を選んで「基準表情に設定」を押すと、その測定に「基準」と表示します。
- 大きなログ欄に、時刻付きの進捗・失敗理由・HTTPステータス・受信本文を追記します。スクロール、選択、Ctrl+A、Ctrl+Cに対応します。

撮影・通信はバックグラウンドで行います。処理中は利用者の切り替えと新しい処理の開始を無効にします。失敗後は操作をやり直せます。

## 準備（Windows PowerShell）

Python 3.11以上とTkinter、カメラが必要です。Python公式のWindows版には通常Tkinterが含まれます。
リポジトリを取得し、そのディレクトリで実行してください。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
Copy-Item config.example.toml config.local.toml
```

`config.local.toml`の`base_url`を、起動済みAPIのアドレスに変更します。
Tailscaleで接続する場合は、サーバのTailscale IPまたは名前を指定します。

```toml
[api]
base_url = "http://100.x.y.z:8000"
connect_timeout_seconds = 5
response_timeout_seconds = 120

[camera]
index = 0

[files]
sample_video = "samples/sample.mp4"
recordings_directory = "recordings"
```

`base_url`にはパスやクエリを含めません。設定したホストへの直接接続を使用します。
相対パスは**設定ファイルがあるディレクトリ**を基準に解決します。
Windowsの絶対パスは`"C:/Users/example/Videos/sample.mp4"`のように`/`で区切るか、TOMLのリテラル文字列（単一引用符）を使ってください。

用意したサンプル動画を`samples/sample.mp4`に置くか、`sample_video`に既存動画の場所を指定してください。
動画は同梱していません。未配置の場合もアプリは起動でき、サンプル送信時に理由を表示します。
撮影動画、サンプル動画、個人用設定はGitの追跡対象から除外しています。

## 起動

```powershell
.\.venv\Scripts\python.exe -m ff_tkinter_app
```

別の設定ファイルを使う場合：

```powershell
.\.venv\Scripts\python.exe -m ff_tkinter_app --config C:/path/to/config.local.toml
```

撮影動画は`recordings_directory`に日時と識別子を付けて保存し、送信後も残します。
撮影に失敗・終了操作で中止した未完成の動画は削除し、送信しません。
ウィンドウを閉じると、撮影を中止してカメラを解放してから終了します。
通信中の場合は通信終了または設定したタイムアウトまで終了を待ちます。タイムアウトはソケット通信の待ち時間です。

## 接続するAPI

[fatigue-analysis-kitのv2 API](https://github.com/us2773/fatigue-analysis-kit/tree/f30d84621280116e5343d3a5fcfb46221ca6b147/api)に接続します。
サーバの起動と利用者の事前登録は、リンク先のREADMEを参照してください。比較結果の取得と表示は比較APIの接続後に扱います。

| 操作 | リクエスト |
| --- | --- |
| 利用者一覧 | `GET /v2/users` |
| 動画送信 | `POST /v2/analyses`。クエリに `pipeline=daily`、`user_id`、`captured_at` を指定し、本文に動画バイナリを送信 |
| 測定履歴 | `GET /v2/users/{user_id}/measurements` |
| 基準表情の設定 | `PUT /v2/users/{user_id}/baseline`。JSON本文に `measurement_id` を指定 |

動画のContent-TypeはMP4が `video/mp4`、MOVが `video/quicktime` です。
HTTP 400・409・500などでも本文を表示し、JSON以外のエラーページもそのまま確認できます。
JSONはインデント付きで表示し、日本語、`null`、未知のキーも含めて確認できます。JSONとして解析できない本文はそのまま表示します。
「測定を保存しました」は、分析応答に測定IDが含まれるときに表示します。分析の状態や特徴量別のエラーは応答本文で確認できます。
`X-Analysis-Mode`ヘッダーがある場合はログに表示します。サンプルAPIの応答は実分析の結果ではありません。

## 3層構成

| 層 | ディレクトリ | 責務 |
| --- | --- | --- |
| 表示層 | `src/ff_tkinter_app/presentation/` | Tkinter、ファイル選択、バックグラウンド処理と表示の連携 |
| アプリケーション層 | `src/ff_tkinter_app/application/` | 撮影→送信の手順、3種類の入力の共通化、外部処理のインターフェース |
| 外部処理層 | `src/ff_tkinter_app/infrastructure/` | OpenCV撮影・保存、標準ライブラリによるHTTP通信 |

`main.py`で設定を読み、外部処理の実装をアプリケーション層に渡します。
アプリケーション層はTkinter・OpenCV・HTTPの具体的な実装を参照しません。
ワーカースレッドからはイベントをキューに渡し、画面更新はTkinterのメインスレッドだけで行います。
撮影は単調増加時計で10秒を計測し、30fpsのMP4へ保存します。カメラのフレーム取得が遅い場合は直前フレームを補って再生時間を保ちます。
実際の停止タイミングはカメラドライバのフレーム読み取り時間の影響を受けます。

## テスト

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

ローカルHTTPサーバで、利用者IDと撮影日時のエンコード、動画の生バイナリ、履歴と基準設定のリクエスト、エラー本文の保持を確認します。
代替カメラと時計で10秒停止、保存とカメラ解放、失敗時の削除・送信抑止を確認します。
GUIのテストは、利用者選択、ファイル送信時の日時入力、履歴の最新選択と基準表示、非同期処理とログを確認します。

サーバとつないで確認するときは、登録済みの利用者を選び、適切な動画を送信します。「測定を保存しました」が表示されたら履歴を開き、該当の撮影日時が表示されること、基準設定後に履歴を開き直しても「基準」の表示が残ることを確認します。別の利用者に切り替えると、その利用者の履歴を確認できます。
