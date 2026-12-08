# ff_tkinter_app

動画を撮影・選択して疲労分析API v2へ送り、利用者ごとの測定履歴と基準表情を確認するWindows向けクライアントです。

## 準備（Windows PowerShell）

Python 3.11以上とTkinterを用意します。アプリで撮影する場合はカメラも用意します。既存の動画ファイルで動作を確認する場合は、ファイル選択から進めます。

撮影時にMP4へ撮影日時を書き込むにはFFmpegの `ffmpeg`、既存の動画から撮影日時を自動取得するには `ffprobe` が必要です。両方にPATHを通し、新しく開いたPowerShellで確認します。

```powershell
ffmpeg -version
```

```powershell
ffprobe -version
```

**実行場所**は、クライアントの `ff_tkinter_app` フォルダです。`.venv` がまだない場合は作成します。

```powershell
python -m venv .venv
```

仮想環境にアプリと依存パッケージをインストールします。

```powershell
.\.venv\Scripts\python.exe -m pip install -e .
```

`config.local.toml` がまだない場合だけ、設定のひな形をコピーします。

```powershell
Copy-Item config.example.toml config.local.toml
```

### APIの接続先を設定する

サーバー側でv2を含むAPIを起動します。起動方法と公開設定は、[開発・運用コマンド集](https://github.com/us2773/fatigue-analysis-kit/wiki/%E9%96%8B%E7%99%BA%E3%83%BB%E9%81%8B%E7%94%A8%E3%82%B3%E3%83%9E%E3%83%B3%E3%83%89%E9%9B%86) と [サーバーAPIのREADME](https://github.com/us2773/fatigue-analysis-kit/blob/feat/user-registration/api/README.md#実分析への接続) を参照します。

`config.local.toml` の `base_url` を、APIを公開しているアドレスに合わせます。同じPCでローカル公開を使う例です。

```toml
[api]
base_url = "http://127.0.0.1:8000"
connect_timeout_seconds = 5
response_timeout_seconds = 120

[camera]
index = 0

[files]
sample_video = "samples/sample.mp4"
recordings_directory = "recordings"
```

Tailscaleで別PCから使う場合は、サーバーのGit管理外の `.env` で `FF_API_HOST` にサーバーのTailscale IPを指定して反映します。クライアントの `base_url` は `http://<サーバーのTailscale IP>:8000` にします。`base_url` はホストとポートまでを指定し、`/v2` などのパスはアプリが付けます。

接続先が応答するか、Tkinterを動かすPCで確認します。別のアドレスに公開している場合はURLを置き換えます。

```powershell
curl.exe --fail-with-body http://127.0.0.1:8000/health
```

`/health` が `"status":"ok"` を返したら、利用者一覧を確認します。

```powershell
curl.exe --fail-with-body http://127.0.0.1:8000/v2/users
```

`users` が空の場合は、次の手順で利用者を登録します。

別PCからタイムアウトする場合は、サーバーの `fatigue-analysis-kit` フォルダで `docker compose --project-name fatigue-analysis-kit -f compose.api.yaml ps api` を実行し、`PORTS` 欄の公開アドレスを確認します。`127.0.0.1:8000` はサーバー内から接続するためのアドレスです。

### 利用者を登録する

登録APIを含むサーバーの `feat/user-registration` を使います。Tkinterの「利用者を登録」を押し、表示名を入力して「登録」を押します。サーバーが利用者IDを発行します。登録後は一覧を再取得し、新しい利用者を選択します。登録と一覧取得のHTTPステータスや応答本文は、メイン画面のログで確認できます。

同じ表示名がある場合は「既存の利用者を使う」を押して一覧から選ぶか、別人として「別の利用者として登録」を押します。同じ表示名の利用者は、一覧ではIDも表示されます。

管理者が利用者IDを指定して登録する場合は、実分析APIの起動後に、**サーバーの `fatigue-analysis-kit` フォルダ**で次を実行します。

```powershell
docker compose --env-file .env --project-name fatigue-analysis-kit -f compose.yaml -f compose.api.yaml -f compose.real.yaml exec -T api python -m fatigue_analysis_api.measurements v2-test '動作確認用'
```

`v2-test` と「動作確認用」は利用者IDと表示名の例です。同じIDで実行すると名前を更新するため、試験では既存の利用者と重ならないIDを使います。Tkinterを開いている場合は「一覧を更新」を押します。サンプルモードで起動している場合は、そのモードで使う登録手順を参照します。[モード別の利用者登録](https://github.com/us2773/fatigue-analysis-kit/blob/feat/user-registration/api/README.md#v2の測定登録と履歴)

### 動画と保存先を設定する

相対パスは、設定ファイルがあるフォルダを基準に解決します。Windowsの絶対パスは `"C:/Users/example/Videos/sample.mp4"` のように `/` で区切るか、TOMLの単一引用符で囲みます。

「サンプル動画を送信」を使う場合は、動画を `samples/sample.mp4` に置くか、`sample_video` に既存動画の場所を指定します。サンプル動画が未配置のときは、送信操作を行うと理由が表示されます。撮影動画、サンプル動画、`config.local.toml` はGit管理外です。

## 起動と操作

```powershell
.\.venv\Scripts\python.exe -m ff_tkinter_app
```

別の設定ファイルを使う場合は、`--config` にパスを指定します。

```powershell
.\.venv\Scripts\python.exe -m ff_tkinter_app --config C:/path/to/config.local.toml
```

1. 画面上部で利用者を選びます。利用者を追加した場合や起動時の接続に失敗した場合は「一覧を更新」を押します。
2. 「撮影して送信（10秒）」「ファイルを選ぶ」「サンプル動画を送信」のいずれかで動画を送ります。撮影では最初のフレームを取得した時刻を使い、撮影・保存を終えてカメラを解放してから送信します。既存のMP4・MOVは動画のメタデータから時差付きの撮影日時を取得し、送信に使った値をログに表示します。取得できない場合は `2026-12-03T09:00:00+09:00` のように、実際の撮影日時を時差付きで入力します。選択や入力をキャンセルすると送信を中止します。
3. 「測定を保存しました」と表示されたら「履歴を開く」を押します。測定は撮影日時の新しい順に表示され、最初に最新の測定が選ばれます。基準にしたい測定を選び「基準表情に設定」を押すと、「基準」の印が付きます。

撮影・通信中は、利用者の切り替えと新しい処理を始める操作が無効になります。操作ログには進捗、HTTPステータス、受信本文が表示されます。ログはスクロールでき、Ctrl+Aで選択し、Ctrl+Cでコピーできます。

撮影動画は `recordings_directory` に日時と識別子を付けて保存し、送信後も残します。
新しく撮影したMP4には最初のフレームを取得した日時を時差付きで記録するため、ファイルから選び直したときも同じ日時を読み取れます。旧版で保存したMP4に撮影日時が入っていない場合は手入力します。
撮影に失敗した場合や終了操作で中止した場合は、未完成の動画を削除します。
ウィンドウを閉じると、撮影を中止してカメラを解放してから終了します。
通信中の場合は通信終了または設定したタイムアウトまで終了を待ちます。タイムアウトはソケット通信の待ち時間です。

## 接続するAPI

画面の操作に対応するv2 APIを示します。比較結果の取得と表示は、比較APIの接続後に扱います。

| 操作 | リクエスト |
| --- | --- |
| 利用者一覧 | `GET /v2/users` |
| 利用者登録 | `POST /v2/users`。表示名を送り、発行された利用者IDを取得 |
| 動画送信 | `POST /v2/analyses`。クエリに `user_id`、`captured_at` を指定し、本文に動画バイナリを送信 |
| 測定履歴 | `GET /v2/users/{user_id}/measurements` |
| 基準表情の設定 | `PUT /v2/users/{user_id}/baseline`。JSON本文に `measurement_id` を指定 |

動画のContent-TypeはMP4が `video/mp4`、MOVが `video/quicktime` です。
応答のJSONはインデント付きで表示します。日本語、`null`、未知のキーも確認できます。HTTPエラーの本文やJSONとして解析できない本文はそのまま表示します。
分析応答に測定IDが含まれるときに「測定を保存しました」と表示します。分析の状態や特徴量別のエラーは応答本文で確認します。
`X-Analysis-Mode` ヘッダーがある場合は、実分析かサンプルかをログで確認できます。

撮影日時の入力画面が出る場合は、動画のメタデータと、クライアントPCで `ffprobe -version` が通るかを確認します。HTTP 500 / `ANALYSIS_FAILED` で `error.stage` が `au_extraction` の場合は、応答の `analysis_id` を控え、サーバーのOpenFace工程ログを確認します。[開発・運用コマンド集](https://github.com/us2773/fatigue-analysis-kit/wiki/%E9%96%8B%E7%99%BA%E3%83%BB%E9%81%8B%E7%94%A8%E3%82%B3%E3%83%9E%E3%83%B3%E3%83%89%E9%9B%86#troubleshooting)

## 3層構成

| 層 | ディレクトリ | 責務 |
| --- | --- | --- |
| 表示層 | `src/ff_tkinter_app/presentation/` | Tkinter、ファイル選択、バックグラウンド処理と表示の連携 |
| アプリケーション層 | `src/ff_tkinter_app/application/` | 撮影と送信の手順、3種類の入力の共通化、外部処理のインターフェース |
| 外部処理層 | `src/ff_tkinter_app/infrastructure/` | OpenCVによる撮影、FFmpegによる撮影日時の書き込み・取得、標準ライブラリによるHTTP通信 |

`main.py`で設定を読み、外部処理の実装をアプリケーション層に渡します。
アプリケーション層はTkinter・OpenCV・HTTPの具体的な実装を参照しません。
ワーカースレッドからはイベントをキューに渡し、画面更新はTkinterのメインスレッドだけで行います。
撮影は単調増加時計で10秒を計測し、30fpsのMP4へ保存します。カメラのフレーム取得が遅い場合は直前フレームを補って再生時間を保ちます。
実際の停止タイミングはカメラドライバのフレーム読み取り時間の影響を受けます。

## テスト

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

ローカルHTTPサーバーで、利用者IDと撮影日時のエンコード、動画の生バイナリ、履歴と基準設定のリクエスト、エラー本文の保持を確認します。
代替カメラと時計で10秒停止、保存とカメラ解放、失敗時の削除・送信抑止を確認します。
GUIのテストは、利用者選択、ファイル送信時の日時自動取得と手入力への切り替え、履歴の最新選択と基準表示、非同期処理とログを確認します。

実サーバーとの接続を確認するときは、登録済みの利用者を選び、「撮影して送信（10秒）」で結果を受け取ります。続けて、保存されたMP4を「ファイルを選ぶ」から送信し、手入力なしで結果を受け取れることを確認します。送信ごとに測定が保存されるため、この確認にはテスト用の利用者を使います。「履歴を開く」で両方の撮影日時を確認し、基準表情を設定したら履歴を開き直して「基準」の印が残ることを確認します。複数の利用者を登録している場合は、切り替え後に選択した利用者の履歴が表示されることも確かめます。

## 比較結果の取得

測定保存後は自動で前回・基準との比較を取得し、既存の分析応答に続けてJSON全文を表示します。比較取得に失敗しても測定は保存済みです。履歴から再試行できます。

履歴の表で測定を選び、「前回との比較」「基準との比較」「前回・基準との比較」から表示する結果を選びます。既存の比較APIで取得し、単独表示では選んだ側のみを表示します。比較元がない場合はnullを表示します。

任意比較は表の選択から独立しています。「この測定と比べて」→「この測定の変化を見る」の左右の枠で、それぞれラジオボタンを選びます。「左と比べた右の結果を表示」を押すと、左の測定と比べた右の変化を表示します。文言は「前回より」に固定します。未選択または同じ測定同士は実行できません。

新しい比較GET APIに対応したサーバーが必要です。値・差・説明・warnings・null・エラーを省略せず表示します。HTTP 200でも比較結果がfailedの場合があるため、本文のstatusを確認してください。クライアント側では特徴量や説明を計算しません。

分析PipelineとKedro環境はサーバーの設定で決定します。クライアントはPipelineを送信しません。
