---
title: "evikit 詳細設計書"
document_type: "detailed_design"
document_number: "EVIKIT-DD-001"
document_role: "normative"
ssot_scope: "module_behavior"
status: "approved"
version: "1.3"
created_at: "2026-12-11"
updated_at: "2027-01-02"
author: "evikit 開発チーム"
owner: "evikit 開発チーム"
purpose: "evikit コアモジュールの関数契約、DTO、実行制御の状態遷移、失敗時契約を定義し、実装・変更時の不整合やバグを防ぐため"
related_documents:
  - "ドキュメントガバナンス（相対パス: ../README.md）"
  - "EVIKIT-BD-001 基本設計書正本（相対パス: ./EVIKIT-BD-001_基本設計書.md）"
  - "EVIKIT-DS-001 データ構造仕様書正本（相対パス: ./EVIKIT-DS-001_データ構造仕様書.md）"
  - "Pythonプロジェクトセットアップガイド（相対パス: ../setup/toml_project_setup.md）"
---

# evikit 詳細設計書（機能・モジュール制御仕様）
**シナリオ実行制御・DB照会・証跡貼付・画面調査・CDP操作の制御仕様**

---

## 1. 概要とSSOT境界

### 1.1 モジュールの目的

`evikit` コアの各モジュール（`cli`、`scenario`、`runner`、`db`、`evidence`、`probe`、`cdp`）について、関数の契約、DTO、実行制御の状態遷移、失敗時の振る舞いを定義する。モジュールの責務分割と依存方向は基本設計書（EVIKIT-BD-001）の C-001〜C-007 に対応する。

### 1.2 単一責任範囲 (SSOT) とデータ境界

- **本書の正本範囲**: `module_behavior`。関数の呼び出し順序、制御フロー、状態遷移、エラー対処契約の正本とする。
- **データ境界 (DTO vs DAO)**: 本書はメモリ上の DTO（`Step`、`Scenario`、`StepResult`、`RunResult`、`PasteResult`）を管理する。ファイルとして保存されるデータ（`db.ini`、証跡画像、調査出力、Excel）の形式は、データ構造仕様書（EVIKIT-DS-001）を正本とする。
- **BDとの関係**: 目的、責務、境界、横断方針は基本設計書を正本とし、本書は機能単位へ具体化する。
- **他文書との関係**: 品質ゲート（静的解析・型検査・テストの実行条件と合格基準）は `toml_project_setup.md`、テストケースと実行結果はテスト計画・結果報告書を正本とし、本書へ再掲しない。
- **外部公開契約**: 外部システムへ提供する API は存在しない。CLI は `--version` の表示とヘルプ出力のみで、外部公開の機能はない。そのため IF/API仕様書は作成しない。`cdp` が利用する Chrome DevTools Protocol と、PostgreSQL への接続は、`evikit` が外部の仕様を利用する側であり、本書は利用方法だけを記載する。Chrome DevTools Protocol の仕様の正本は公式リファレンスとし（URL は F-014）、`evikit` が使う命令は F-014 に記載する。
- **責務の対象外**: 保存形式・ファイル配置（DS）、モジュール構成と安全設計方針（BD）、業務固有の画面操作（`Adapter` 実装側）。
- **矛盾時の扱い**: 文書の更新日ではなく、該当する `ssot_scope` の正本を更新し、関連文書を追従させる。

---

## 2. インターフェースと DTO (Data Transfer Object) 仕様

### 2.1 対象機能一覧

| 機能ID | 関数・機能名                                    | モジュール        | 呼び出し元               | 主な呼び出し先                       | 同期 / 非同期 | 冪等性       | 外部副作用                                    | 公開範囲 |
| :----- | :---------------------------------------------- | :---------------- | :----------------------- | :----------------------------------- | :-----------: | :----------- | :-------------------------------------------- | :------: |
| F-001  | `main` / `build_parser`                         | `evikit.cli`      | コンソール、利用側       | `argparse`                           | 同期          | あり         | 標準出力へのヘルプ・版数表示                  | 内部     |
| F-002  | `run`                                           | `evikit.runner`   | 利用側スクリプト         | `_run_step`、`Adapter.go_home`       | 同期          | なし         | 証跡ディレクトリ作成、画像保存、後片付け操作  | 内部     |
| F-003  | `_run_step`                                     | `evikit.runner`   | `run`                    | `Adapter.perform`、`_manual`         | 同期          | なし         | 画像保存、画面操作                            | 内部     |
| F-004  | `_manual`                                       | `evikit.runner`   | `_run_step`              | `Adapter.wait_user`、`screenshot`    | 同期          | なし         | 利用者への入力待ち、画像保存                  | 内部     |
| F-005  | `safe_name` / `_image_path`                     | `evikit.runner`   | `_run_step`、`_manual`   | なし                                 | 同期          | あり         | なし                                          | 内部     |
| F-006  | `check_select`                                  | `evikit.db`       | `query_rows`、利用側     | なし                                 | 同期          | あり         | なし                                          | 内部     |
| F-007  | `read_config`                                   | `evikit.db`       | `query_rows`             | `configparser`                       | 同期          | あり         | 設定ファイルの読み取り                        | 内部     |
| F-008  | `query_rows`                                    | `evikit.db`       | 利用側スクリプト         | `check_select`、`read_config`、`psycopg2` | 同期     | あり（読み取りのみ） | DB 接続、SELECT 実行、ロールバック      | 内部     |
| F-009  | `scaled_size` / `find_headings`                 | `evikit.evidence` | `paste`                  | なし                                 | 同期          | あり         | なし                                          | 内部     |
| F-010  | `paste`                                         | `evikit.evidence` | 利用側スクリプト         | `find_headings`、`scaled_size`、`openpyxl`、`Pillow` | 同期 | 条件付き（出力先を上書き） | 出力 xlsx の保存          | 内部     |
| F-011  | `snapshot` / `summarize`                        | `evikit.probe`    | `run_probe`              | `Browser.evaluate`                   | 同期          | あり         | なし（画面は読み取りのみ）                    | 内部     |
| F-012  | `run_probe`                                     | `evikit.probe`    | 利用側スクリプト         | `Adapter.wait_user`、`snapshot`      | 同期          | なし         | 調査出力（PNG・HTML・JSON）の保存             | 内部     |
| F-013  | `Browser.__init__` / `Browser.close`            | `evikit.cdp`      | 利用側、`Adapter` 実装   | `subprocess`、`websockets`           | 同期          | なし         | Edge プロセスの起動・終了、一時プロファイル作成・削除 | 内部 |
| F-014  | `Browser` の操作（`call`、`evaluate`、`click_*`、`wait_*`、`press_key`、`screenshot`、`navigate`、`is_visible`） | `evikit.cdp` | `Adapter` 実装、`probe` | CDP (WebSocket) | 同期 | なし（操作による） | 画面操作、スクリーンショット保存 | 内部 |
| F-015  | `result_to_dict`                                | `evikit.report`   | `write_report`、利用側   | なし                                 | 同期          | あり         | なし                                          | 内部     |
| F-016  | `format_markdown`                               | `evikit.report`   | `write_report`、利用側   | なし                                 | 同期          | あり         | なし                                          | 内部     |
| F-017  | `format_issues_text`                            | `evikit.report`   | `write_report`、利用側   | なし                                 | 同期          | あり         | なし                                          | 内部     |
| F-018  | `write_report`                                  | `evikit.report`   | 利用側スクリプト         | `result_to_dict`、`format_markdown`、`format_issues_text` | 同期 | なし（出力先を上書き） | `result.json`、`記録.md`、`issues.txt` の保存 | 内部 |

### 2.2 主要関数・機能の契約

#### 機能契約（機能ID: F-001）

- **対象機能・関数名**: `evikit.cli.main(argv=None) -> int`
- **機能概要**: 引数を解析し、ヘルプを標準出力へ表示して終了コード 0 を返す。`--version` 指定時は `evikit <版数>` を表示して終了する。サブコマンドは現時点で存在しない。
- **事前条件**: なし。
- **事後条件**: 戻り値は常に 0。不正な引数は `argparse` が `SystemExit`（終了コード 2）で終了する。
- **タイムアウト / キャンセル**: 該当なし。
- **ログ・メトリクス・相関ID**: 該当なし。

#### 機能契約（機能ID: F-002）

- **対象機能・関数名**: `evikit.runner.run(scenario, adapter, evidence_dir, max_retry=2, log=print) -> RunResult`
- **機能概要**: シナリオの手順を `scenario.steps` の順に 1 件ずつ実行し、結果を `RunResult` に集約する。終了時（正常・中断・例外）に、条件を満たす場合は後片付け `Adapter.go_home()` を必ず試行する。
- **事前条件**: `adapter` が `Adapter` Protocol の 4 操作（`perform`、`wait_user`、`screenshot`、`go_home`）を実装している。`evidence_dir` が書き込み可能である。`max_retry` は 0 以上（負数は `ValueError`）。
- **事後条件**:
  - `evidence_dir/No.<case>/` を作成済み（既存でもエラーにしない）。
  - 正常終了時は、全手順分の `StepResult` が `RunResult.steps` に順序どおり入っている。
  - 後片付け条件（`uses_edit_mode` が真、かつ `cleanup == "go_home"`）を満たす場合、`cleanup_ok` は `go_home()` 成功で `True`、失敗で `False`（`cleanup_error` に `型名: メッセージ` を保存）。条件を満たさない場合は `None` のまま。
  - `KeyboardInterrupt` を受けた場合は `aborted=True` で結果を返す（例外は再送出しない）。それまでに完了した手順の結果は保持する。
- **タイムアウト / キャンセル**: 全体のタイムアウトは持たない。キャンセルは `KeyboardInterrupt` のみを扱う。
- **ログ・メトリクス・相関ID**: `log` コールバックへ、失敗した試行（手順番号・試行回数・原因）、中断、後片付け失敗の警告を出力する。相関 ID は持たない。

#### 機能契約（機能ID: F-003）

- **対象機能・関数名**: `evikit.runner._run_step(step, adapter, case_dir, max_retry, log) -> StepResult`
- **機能概要**: 1 手順を `step.mode` に従って実行する。`mode == "auto"` は自動実行、それ以外の値はすべて手動として扱う。
- **事前条件**: `case_dir` が存在する。
- **事後条件**:
  - 自動成功: `perform` の途中で `capture(i)` により撮影した画像と、`perform` 後に未撮影の見出しの画像を `StepResult.images` に格納する。
  - 自動失敗（`StepError` が `1 + max_retry` 回続いた場合）: 失敗画面を `<手順番号2桁>_step<手順番号>_fail.png` として保存を試み、`mode_used="manual(fallback)"` へ切り替えて `_manual` を呼ぶ。
  - 各試行の開始時および `StepError` 捕捉時に、その手順の `captured` と `StepResult.images` を初期化し、失敗試行の途中撮影画像が次回試行や手動フォールバック後の結果に残らないようにする。
  - 失敗画面の保存に失敗した場合は、保存失敗を無視して `note` に原因だけを記録し、手動へ続行する。
  - 手動: `_manual` の結果を返す。`mode_used` は `step.mode` の値のまま保持する。
- **タイムアウト / キャンセル**: 再試行間の待機時間は設けない（即時再試行）。
- **ログ・メトリクス・相関ID**: 自動失敗のたびに `log` へ出力する。

#### 機能契約（機能ID: F-004）

- **対象機能・関数名**: `evikit.runner._manual(step, adapter, case_dir, res, log, prompt) -> None`
- **機能概要**: 利用者の操作を待ち、見出しごとの撮影合図（`"shot"`）で画面を撮影する。`step.shots` が空の場合は撮影せず、`wait_user(with_shot=False)` を 1 回だけ呼ぶ。
- **事後条件**: `"shot"` 以外の合図（`"next"` 等）を受けた時点で、その見出し以降の撮影を中止し、`res.note` に `撮影されませんでした: <未撮影の見出し一覧>` を追記して終了する。

#### 機能契約（機能ID: F-005）

- **対象機能・関数名**: `safe_name(text) -> str`、`_image_path(step, case_dir, heading=None, suffix="") -> Path`
- **機能概要**: ファイル名に使えない文字（`\ / : * ? " < > |` と空白類）を `_` へ置換し、前後の `_` を除去して先頭 80 文字に切り詰める。結果が空なら `shot` を返す。`_image_path` は `<case_dir>/<手順番号2桁>_<safe_name(見出し または step<手順番号>)><suffix>.png` を返す。

#### 機能契約（機能ID: F-006）

- **対象機能・関数名**: `evikit.db.check_select(sql) -> str`
- **機能概要**: 前後の空白と末尾の `;` を除いた SQL を返す。検査用に先頭の SQL コメント（`-- ...` および `/* ... */`）を除いた上で、先頭語が `select` または `with`（大文字小文字不問、直後の単語境界を許容し `SELECT(1)` も許可）の単一文だけを許可する。
- **事後条件**: 空文字・空白のみ・`;` のみ、および許可しない先頭語は `DbError` とする。本文に `;` が残る場合は複文として拒否する（文字列リテラル内の `;` も拒否対象になる）。

#### 機能契約（機能ID: F-007）

- **対象機能・関数名**: `evikit.db.read_config(path=CONFIG) -> dict`
- **機能概要**: `db.ini` の `[db]`、なければ `[postgresql]` セクションを読み、接続情報の辞書を返す。キー名の別名（`dbname` / `database`）、既定値（`port=5432`、`schema=public`）、必須項目（`host`、`dbname`、`user`、`password`）はデータ構造仕様書（EVIKIT-DS-001）の 2.2 を正本とする。
- **事後条件**: ファイルがない、セクションがない、必須項目が欠けている、`schema` が識別子（`^[A-Za-z_][A-Za-z0-9_]*$`）に一致しない場合は `DbError`。欠けた項目名は通知するが、値（パスワード・不正な `schema` 文字列等）は例外メッセージに含めない。

#### 機能契約（機能ID: F-008）

- **対象機能・関数名**: `evikit.db.query_rows(sql, path=CONFIG) -> list[dict]`
- **機能概要**: `check_select` と `read_config` を通した上で DB へ接続し、読み取り専用セッションで SELECT を実行して、行ごとの辞書のリストを返す。
- **事前条件**: `psycopg2` が導入済みである。`psycopg2` は関数内で読み込むため、未導入の場合は SQL の検査より前に `ImportError` となる。
- **事後条件**:
  - 接続時に `connect_timeout=10`（秒）を指定し、`search_path` をスキーマに設定する。
  - セッションを `readonly=True`、`autocommit=False` に設定する。
  - すべての値は文字列へ変換し、前後の空白を除去する（固定長文字列の末尾空白対策）。`NULL` は空文字にする。`cur.description` が `None` の場合は空リストを返す。
  - 正常・異常のいずれの場合も、`finally` で `rollback` と `close` を実行する。
  - `check_select` による検査は第一防御、読み取り専用セッションは第二防御とする。`WITH` で始まる更新系の文は、DB 側の読み取り専用で拒否される。
- **タイムアウト / キャンセル**: 接続は 10 秒。クエリ実行のタイムアウトは設定しない。
- **ログ・メトリクス・相関ID**: 例外メッセージには `psycopg2` の例外の型名だけを含め、接続情報・SQL・DB サーバーのメッセージは含めない。

#### 機能契約（機能ID: F-009、F-010）

- **対象機能・関数名**: `scaled_size(width, height)`、`find_headings(ws)`、`paste(src, dst, case, images) -> PasteResult`
- **機能概要**: `images`（見出し→画像パス）を、元ブック `src` のシート `No.<case>` の見出し直下へ貼り、別ファイル `dst` に保存する。
  - `scaled_size`: 幅 1000px・高さ 470px に収まる縮小率（拡大はしない、最大 1.0）で寸法を計算し、各辺は最小 1 とする。
  - `find_headings`: シートの B 列から、`【手順<数字>】` で始まる文字列を探し、見出し文字列→行番号の辞書を返す。同一の見出しが複数ある場合は最初の行を採用する。
- **事前条件**: `src` と `dst` が同一パスでない（解決後のパスで比較する）。
- **事後条件**:
  - 画像は見出し行の次の行（`B<行+1>`）に配置する。
  - 見出しがシートにない場合は `missing_heading`、画像ファイルが存在しない場合は `missing_file` に記録して処理を続行する。いずれも例外にしない。
  - `src` は変更しない。`dst` は処理の最後に 1 回だけ保存する（貼付件数が 0 件でも保存する）。
- **外部公開時の互換性・認証**: 該当なし。

#### 機能契約（機能ID: F-011、F-012）

- **対象機能・関数名**: `snapshot(browser)`、`summarize(snap)`、`run_probe(adapter, out_dir, log=print) -> list[Path]`
- **機能概要**: 利用者が撮影合図（F9）を送るたびに、`out_dir` へ `state_<連番2桁>.png`、`.html`、`.json` を保存し、保存した PNG のパスのリストを返す。合図が `"shot"` 以外（Enter 等）になったら終了する。クリックや入力はツールからは行わない（読み取りのみ）。
- **事前条件**: `adapter` が `wait_user` と、`evaluate`・`screenshot` を持つ `browser` 属性を提供する。
- **事後条件**: `out_dir` を作成済み（既存でもエラーにしない）。1 回も記録しないまま終了した場合は空のリストを返す。テキストファイルは UTF-8、LF で保存する。
- **ログ・メトリクス・相関ID**: 記録ごとに `summarize` の要約（要素数、操作できる要素数、canvas・svg・iframe・Shadow DOM の数）を `log` へ出力する。

#### 機能契約（機能ID: F-013）

- **対象機能・関数名**: `evikit.cdp.Browser(url="about:blank", headless=False, timeout=15.0, edge_path=None)`、`close()`
- **機能概要**: 専用の一時プロファイルで Edge を起動し、`--remote-debugging-port`（空きポートを自動選択）経由で 1 ページへ WebSocket 接続する。通常表示は `--app=<url>`、ヘッドレスは `--headless=new` で起動し、画面サイズを 1680×1050 に揃える。
- **事前条件**: Edge（`edge_path` 指定、または既定のインストール先 2 か所）が存在する。存在しなければ `CdpError`。
- **事後条件**:
  - 接続後、`Page` と `Runtime` を有効化し、F9（`shot`）と F10（`next`）を検知する監視スクリプトを新規ドキュメントにも注入する。
  - 初期化中に例外が起きた場合は `close()` を実行してから例外を再送出する（プロセスと一時プロファイルを残さない）。
  - `close()` は WebSocket を閉じ、Edge プロセスを終了（5 秒待って終了しなければ強制終了）し、一時プロファイルを削除する。各段階の失敗は無視して後続を続行する。
- **タイムアウト / キャンセル**: ページ接続先 URL の取得は最大 20 秒、WebSocket 接続は 10 秒。`ping_interval=None` とし、長時間の無通信でも切断しない。
- **ログ・メトリクス・相関ID**: メッセージ ID（`_id`）を連番で採番して応答と対応付ける。受信したイベントは `events` へ蓄積する。

#### 機能契約（機能ID: F-014）

- **対象機能・関数名**: `Browser.call`、`evaluate`、`wait_until`、`wait_text`、`wait_load`、`navigate`、`click_text`、`click_css`、`click_row`、`press_key`、`screenshot`、`is_visible`
- **機能概要**:
  - `call`: CDP コマンドを送り、同じ ID の応答を待つ。既定のタイムアウトは 30 秒。ID が異なる受信メッセージのうち、イベントは `events` へ保存する。
  - `click_text` / `click_css` / `click_row`: 画面に見えている要素を、表示文字・CSS・表の行のいずれかで探し、中心座標へ実マウスイベント（移動・押下・解放）を送る。要素は `Browser.timeout`（既定 15 秒）の間、0.2 秒間隔で再探索する。
  - 文字検索は空白・改行を無視し、`exact=True` では完全一致、`False` では部分一致とする。複数一致した場合は、他の一致要素を内包する外側の要素を除外し、`index` 番目（負数は後ろから）を選ぶ。
  - `wait_until` / `wait_text`: 条件が真になるまで 0.2 秒間隔で評価する。評価中の `CdpError` は画面切り替え中とみなして無視する。
- **事前条件**: `Browser` が初期化済みで接続中である。
- **事後条件**: 要素が見つからない場合は `CdpError`（`画面に<対象>が見つかりません`）。ブラウザが閉じられた場合は `CdpError`（`ブラウザが閉じられました`）。受信待ちで `TimeoutError` が発生した場合も `CdpError`（`<method> がタイムアウトしました`）へ変換する。
- **制約**: iframe と Shadow DOM 内の要素、ブラウザ標準ダイアログ（`alert`、`confirm`）は対象外とする（基本設計書 1.1）。

**CDP のメッセージ形式**（`Browser.call` が扱う。形式の正本は公式リファレンス）

| 種別 | 形 | 備考 |
| :--- | :--- | :--- |
| 要求 | `id`、`method`、`params` を持つ JSON | `id` は命令ごとの通し番号（`Browser._id`。送る直前に 1 増やす）。HTML 要素の `id` ではない。送る側が自由に付けられ、`evikit` は 1 から連番にする |
| 応答 | 要求と同じ `id` と、`result`（成功）または `error`（失敗） | `error` は `CdpError`（`<命令名>: <メッセージ>`）にする |
| 通知（イベント） | `id` を持たず、`method` と `params` を持つ JSON | `events` へ蓄積する。応答の待ちは続ける |

**使用する CDP の命令**（`evikit` が使うのは次の 9 種類。命令名と引数の形は CDP の仕様で固定。どれを、どの順で使うかは本書が定める）

| 命令 | 使う場面 | 主な引数 |
| :--- | :--- | :--- |
| `Page.enable`、`Runtime.enable` | 起動時（この順） | なし |
| `Page.addScriptToEvaluateOnNewDocument` | 起動時。キー合図の監視スクリプトを、以降に開く画面へ自動で入れる | `source` |
| `Emulation.setDeviceMetricsOverride` | ヘッドレスの起動時のみ。画面を 1680×1050 に揃える | 幅、高さ、倍率 1、モバイルでない |
| `Page.navigate` | `navigate(url)`、ヘッドレスの起動時（URL が `about:blank` 以外） | `url` |
| `Runtime.evaluate` | ページ内の JavaScript 実行。要素探索、待機、状態の読み取りのすべて | `expression`、値で返す、Promise の完了を待つ |
| `Input.dispatchMouseEvent` | クリック。移動、押下、解放の 3 回 | 種別、座標 x と y、左ボタン、クリック回数 1 |
| `Input.dispatchKeyEvent` | `press_key`。押下と解放の 2 回 | 種別（`rawKeyDown`、`keyUp`）、`key`、`code`、仮想キーコード |
| `Page.captureScreenshot` | `screenshot` | 形式 `png`。結果は base64 で、デコードして保存する |

DOM の操作は、CDP の DOM 専用の命令を使わず、`Runtime.evaluate` でページ内に JavaScript を送って行う。DOM は読み取りのみで、書き換えない（スクロールと、キー監視の追加を除く）。

**ページ内で実行するスクリプト**

| 名前 | 役割 | 返す値 |
| :--- | :--- | :--- |
| `FIND_JS` | 見えている要素から、表示文字が一致するものを探す（空白・改行を無視、内側を優先） | `found`、一致数 `n`、中心の座標 `x`・`y` |
| `ROW_JS` | 表の行（セルの文字が一致）の、選択用ラジオボタンを探す | `found`、`x`、`y` |
| `CSS_JS` | CSS セレクタに合う、見えている要素を探す | `found`、`x`、`y` |
| `KEY_HOOK` | F9 で `window.__signal` に `shot`、F10 で `next` を入れる。ブラウザ本来の動作は止める | なし |

**参照**: 命令名・引数・戻り値の仕様の正本は、CDP の公式リファレンス（https://chromedevtools.github.io/devtools-protocol/ ）とする。本書は、`evikit` が使う命令と使い方だけを定める。

#### 機能契約（機能ID: F-015〜F-018）

- **対象機能・関数名**: `evikit.report` の `result_to_dict(result) -> dict[str, Any]`、`format_markdown(result) -> str`、`format_issues_text(result) -> str`、`write_report(result, out_dir) -> dict[str, Path]`。
- **機能概要**: `RunResult` / `StepResult` をテキスト形式（JSON・Markdown・要確認抽出テキスト）へ整形・保存する。画像バイナリ、DOM 全体、DB 接続情報は含めず、画像ファイルは開かない。
- **事前条件**: `result` が `RunResult` であること。`write_report` は `out_dir` が書き込み可能であること。
- **全体 `status` の判定優先順**:
  1. `aborted` が真なら `"aborted"`
  2. `cleanup_ok is False`、またはいずれかの手順が `status != "done"` なら `"failed"`
  3. いずれかの手順が `mode_used == "manual(fallback)"` なら `"fallback"`
  4. いずれかの手順の `note` に `撮影されませんでした:` を含むなら `"incomplete"`
  5. それ以外は `"done"`
- **事後条件**:
  - `result_to_dict`: `images` は見出し→パス文字列（`str(path)`）の辞書へ変換する。
  - `format_markdown`: セル内の改行を空白 1 つへ畳み、`|` を `\|` へエスケープした表を含む UTF-8・LF 文字列（末尾改行あり）を返す。
  - `format_issues_text`: 中断・後片付け失敗・`status != "done"`・`mode_used == "manual(fallback)"`・未撮影（`note` に `撮影されませんでした:` を含む手順）のみを列挙する。該当なしの場合は `No.<case>: 問題なし` の 1 行を返す。
  - `write_report`: `out_dir` を作成し、`result.json`、`記録.md`、`issues.txt` を UTF-8（BOM なし）・LF で保存して `{"json", "markdown", "issues"}` の辞書を返す。既存ファイルは上書きする。
- **出力スキーマの正本**: ファイル配置・JSON フィールド・文字コード契約はデータ構造仕様書（EVIKIT-DS-001）を正本とする。
- **タイムアウト / キャンセル**: 該当なし。

### 2.3 入力 DTO スキーマ・パラメータ仕様

#### 対象機能ID: F-002（`Scenario` と `Step`）

| パラメータ名 / フィールド | データ型      |   必須性    |  NULL可  | デフォルト値 | バリデーションルール・入力制約                                   | 例・備考                          |
| :------------------------ | :------------ | :---------: | :------: | :----------- | :--------------------------------------------------------------- | :-------------------------------- |
| `Scenario.case`           | `int`         | 必須        | 不可     | なし         | 証跡ディレクトリ `No.<case>` とシート名 `No.<case>` に使う       | `1`                               |
| `Scenario.steps`          | `list[Step]`  | 任意        | 不可     | 空リスト     | 配列の順に実行する。重複する `no` の検査はしない                 |                                   |
| `Scenario.uses_edit_mode` | `bool`        | 任意        | 不可     | `False`      | 真の場合のみ後片付けの対象になる                                 |                                   |
| `Scenario.cleanup`        | `str`         | 任意        | 不可     | `"go_home"`  | `"go_home"` のみ実行する。それ以外の値は後片付けしない           |                                   |
| `Step.no`                 | `int`         | 必須        | 不可     | なし         | ファイル名の 2 桁連番になる（0 埋め）。99 を超えても桁が増えるだけで動作する |                                |
| `Step.mode`               | `str`         | 任意        | 不可     | `"auto"`     | `"auto"` は自動。それ以外は手動として扱う                        | `"manual"`                        |
| `Step.shots`              | `list[str]`   | 任意        | 不可     | 空リスト     | 撮影する画面の見出し。Excel の見出し（`【手順n】…`）と完全一致させる | `["【手順1】画面表示"]`        |
| `Step.note`               | `str`         | 任意        | 不可     | 空文字       | 手動時の案内文。空の場合は既定文言を使う                         |                                   |
| `Step.do`                 | `str`         | 任意        | 不可     | 空文字       | 自動手順の内容記述。`Adapter` 実装が解釈する                     |                                   |

#### 対象機能ID: F-002（`run` の引数）

| パラメータ名   | データ型              |   必須性 | NULL可 | デフォルト値 | バリデーションルール・入力制約                           |
| :------------- | :-------------------- | :------: | :----: | :----------- | :------------------------------------------------------- |
| `adapter`      | `Adapter`             | 必須     | 不可   | なし         | Protocol の 4 操作を実装する。実行時の型検査はしない     |
| `evidence_dir` | `Path` / `str`        | 必須     | 不可   | なし         | 書き込み可能なディレクトリ                               |
| `max_retry`    | `int`                 | 任意     | 不可   | `2`          | 試行回数は `1 + max_retry`。0 以上を想定し、検査はしない |
| `log`          | `Callable[[str], None]` | 任意   | 不可   | `print`      | 進行・警告メッセージの出力先                             |

#### 対象機能ID: F-008（`query_rows`）、F-010（`paste`）、F-014（`Browser` 操作）

| 機能ID | パラメータ名            | データ型               |   必須性 | 制約                                                         |
| :----- | :---------------------- | :--------------------- | :------: | :----------------------------------------------------------- |
| F-008  | `sql`                   | `str`                  | 必須     | `SELECT` / `WITH` の単一文                                   |
| F-008  | `path`                  | `Path`                 | 任意     | 既定は `config/db.ini`（実行時のカレントディレクトリ基準）   |
| F-010  | `src`、`dst`            | `str` / `Path`         | 必須     | 同一パス不可。`dst` が既存の場合は上書きする                 |
| F-010  | `case`                  | `int`                  | 必須     | シート名 `No.<case>` が存在すること                          |
| F-010  | `images`                | `dict[str, str / Path]` | 必須    | 見出し→画像ファイル。画像は Pillow で開ける形式               |
| F-014  | `text`、`exact`、`within`、`index` | `str`、`bool`、`str / None`、`int` | `text` のみ必須 | `within` は探索範囲の CSS セレクタ。`index=-1` は最後の一致 |

### 2.4 出力 DTO スキーマ・戻り値仕様

#### 対象機能ID: F-002、F-003、F-004

- **正常時の戻り値 DTO**: `RunResult`。1 回のシナリオ実行全体の結果。

| フィールド（`RunResult`） | データ型             | 必須性 | NULL可 | 正常時の意味・制約                                                                 |
| :------------------------ | :------------------- | :----: | :----: | :--------------------------------------------------------------------------------- |
| `case`                    | `int`                | 必須   | 不可   | 実行したシナリオの `case`                                                          |
| `steps`                   | `list[StepResult]`   | 必須   | 不可   | 実行した手順の結果。中断時は完了分のみ                                             |
| `cleanup_ok`              | `bool` / `None`      | 必須   | 可     | `None`: 後片付け対象外。`True`: 成功。`False`: 失敗（排他が残る可能性）            |
| `cleanup_error`           | `str`                | 必須   | 不可   | 後片付け失敗時の `型名: メッセージ`。それ以外は空文字                              |
| `aborted`                 | `bool`               | 必須   | 不可   | `KeyboardInterrupt` で中断した場合に真                                             |

| フィールド（`StepResult`） | データ型            | 必須性 | NULL可 | 正常時の意味・制約                                                                          |
| :------------------------- | :------------------ | :----: | :----: | :------------------------------------------------------------------------------------------ |
| `no`                       | `int`               | 必須   | 不可   | `Step.no`                                                                                   |
| `mode_used`                | `str`               | 必須   | 不可   | `auto`、`manual`（`Step.mode` の値）、`manual(fallback)`（自動失敗後の手動）                |
| `status`                   | `str`               | 必須   | 不可   | `done` または `failed`。現行実装は `done` のみを設定する（第 7 章）                         |
| `images`                   | `dict[str, Path]`   | 必須   | 不可   | 見出し→保存した画像のパス                                                                   |
| `note`                     | `str`               | 必須   | 不可   | 自動失敗の原因、未撮影の見出しなどの補足                                                    |

- `RunResult.images_by_heading()` は、全手順の `images` を手順順にマージして返す。同一の見出しがある場合は後の手順の画像で上書きする。引数 `scenario` は現行実装では使用しない。
- **異常時の戻り値 / 例外**: `StepError` 以外の例外（`Adapter` の `screenshot` や `wait_user` が送出する例外を含む）は、後片付けを実行した後で呼び出し元へ伝播する。この場合 `RunResult` は返らず、`cleanup_ok` などは呼び出し元から参照できない。
- **再試行可否**: 自動手順のみ、`StepError` に限り `max_retry` 回まで再試行する。操作が冪等であることは `Adapter` 実装の責任とする。
- **相関ID・監査情報**: 証跡画像のファイル名（`<手順番号>_<見出し>.png`）で手順と対応付ける。

#### 対象機能ID: F-008（`query_rows`）

- **正常時の戻り値**: `list[dict[str, str]]`。キーは列名、値は文字列（`NULL` は空文字、前後の空白は除去）。0 行の場合は空リスト。
- **異常時の戻り値 / 例外**: `DbError`（接続失敗、SQL 実行失敗、設定不備、SQL 検査不合格）。
- **再試行可否**: 可（読み取りのみで副作用がない）。ただし再試行の制御は呼び出し側が行う。

#### 対象機能ID: F-010（`paste`）

| フィールド（`PasteResult`） | データ型                  | 必須性 | NULL可 | 正常時の意味・制約                                  |
| :-------------------------- | :------------------------ | :----: | :----: | :-------------------------------------------------- |
| `pasted`                    | `list[tuple[str, str]]`   | 必須   | 不可   | 貼付できた（見出し, 画像パス）の組                  |
| `missing_heading`           | `list[str]`               | 必須   | 不可   | シートに見出しがなく、貼れなかった見出し            |
| `missing_file`              | `list[str]`               | 必須   | 不可   | 画像ファイルが存在せず、貼れなかったパス            |

- **異常時の戻り値 / 例外**: `src` と `dst` が同一パスなら `ValueError`、シート `No.<case>` がなければ `KeyError`。画像が壊れている場合は `Pillow` の例外を伝播する（この場合 `dst` は保存されない）。
- **再試行可否**: 可。`dst` を毎回作り直すため、再実行しても `src` は変化しない。

#### 対象機能ID: F-011、F-012（`snapshot` の戻り値）

- **正常時の戻り値**: 画面構造の辞書。`title`、`url`、`counts`、`viewport`、`interactive`、`text_head` を含む。各フィールドの型・上限はデータ構造仕様書（EVIKIT-DS-001）の 2.2 を正本とする。

---

## 3. 処理フロー・シーケンス・状態遷移ロジック (Mermaid 図)

### 3.1 処理フロー・シーケンス / 状態遷移図

- **図の正本**: 状態遷移図と状態遷移表（3.2）を併用し、矛盾した場合は状態遷移表を正本とする。
- **対象機能ID**: F-002、F-003、F-004

#### A. 1 手順の実行状態遷移図 (State Diagram)

```mermaid
stateDiagram-v2
    [*] --> ModeCheck: 手順開始
    ModeCheck --> AutoTry: mode が auto
    ModeCheck --> ManualWait: mode が auto 以外

    AutoTry --> AutoShots: perform 成功
    AutoTry --> AutoTry: StepError かつ 試行回数 未満 1+max_retry
    AutoTry --> FailCapture: StepError かつ 試行回数 到達

    AutoShots --> Done: 未撮影の見出しを撮影

    FailCapture --> ManualFallback: 失敗画面を保存 保存失敗は無視
    ManualFallback --> ManualWait: mode_used を manual fallback に設定

    ManualWait --> Done: 全見出しで shot 受信 または 見出しなし
    ManualWait --> Done: shot 以外を受信 残りは未撮影として記録

    Done --> [*]
```

#### B. シナリオ実行のシーケンス図 (Sequence Diagram)

```mermaid
sequenceDiagram
    autonumber
    participant Caller as 呼び出し元
    participant Runner as runner.run
    participant Adapter as Adapter 実装
    participant FS as 証跡ディレクトリ

    Caller->>Runner: run(scenario, adapter, evidence_dir)
    Runner->>FS: No.case ディレクトリ作成
    loop 手順ごと
        Runner->>Adapter: perform(step, capture) または wait_user
        Adapter-->>Runner: 成功 / StepError / 合図
        Runner->>Adapter: screenshot(path)
        Adapter->>FS: PNG 保存
    end
    alt 後片付け条件を満たす
        Runner->>Adapter: go_home()
        Adapter-->>Runner: 成功 / 例外
    end
    Runner-->>Caller: RunResult
```

#### C. DB 照会のシーケンス図

```mermaid
sequenceDiagram
    autonumber
    participant Caller as 呼び出し元
    participant Db as db.query_rows
    participant PG as PostgreSQL

    Caller->>Db: query_rows(sql)
    Db->>Db: check_select(sql) 単一の SELECT または WITH
    Db->>Db: read_config(db.ini)
    Db->>PG: connect(connect_timeout=10)
    Db->>PG: set_session(readonly=True, autocommit=False)
    Db->>PG: execute(sql)
    PG-->>Db: 行
    Db->>PG: rollback と close
    Db-->>Caller: 行の辞書リスト
```

### 3.2 状態遷移およびルーティングルール

- **初期状態**: `ModeCheck`（`_run_step` の開始）。
- **終端状態**: `Done`（正常終了）。手順単位では異常終了の状態を持たず、自動失敗は手動へ移行して `Done` に至る。例外の伝播と中断は、シナリオ単位（`run`）で扱う。
- **状態不変条件**: `Done` に至った `StepResult` は `images` の値がすべて保存済みの画像パスである。`mode_used` が `manual(fallback)` の場合、`note` に自動失敗の原因が入る。
- **未定義イベントの扱い**: `Adapter.wait_user` が `shot` / `next` 以外の文字列を返した場合は、`shot` 以外として扱い、撮影を中止する。

| 現在の状態     | 実行結果 / 評価フラグ             | 次の状態         | 遷移判定条件・閾値ルール                           | 副作用・ログ                                   |
| :------------- | :-------------------------------- | :--------------- | :------------------------------------------------- | :--------------------------------------------- |
| `ModeCheck`    | `mode == "auto"`                  | `AutoTry`        | 文字列の完全一致                                   | なし                                           |
| `ModeCheck`    | それ以外                          | `ManualWait`     | `mode` が未知の値でも手動                          | なし                                           |
| `AutoTry`      | `perform` 成功                    | `AutoShots`      | 例外なし                                           | なし                                           |
| `AutoTry`      | `StepError`、試行回数が未達       | `AutoTry`        | 試行回数 `< 1 + max_retry`                         | 失敗ログ出力（待機なし）                       |
| `AutoTry`      | `StepError`、試行回数が到達       | `FailCapture`    | 試行回数 `== 1 + max_retry`                        | 失敗ログ出力                                   |
| `AutoTry`      | `StepError` 以外の例外            | （手順を中断）   | 捕捉しない                                         | 例外が `run` の `finally` へ伝播               |
| `AutoShots`    | 未撮影の見出しあり                | `Done`           | `capture(i)` で撮影済みの添字は除外                | PNG 保存                                       |
| `FailCapture`  | 画面保存の成否に関係なし          | `ManualFallback` | 保存失敗は握りつぶす                               | `*_fail.png` 保存、`note` 設定                 |
| `ManualFallback` | 常時                            | `ManualWait`     | `mode_used = "manual(fallback)"`                   | 案内文に `note` または `do` を使用             |
| `ManualWait`   | `shot` を見出しの数だけ受信       | `Done`           | 見出しごとに 1 回待つ                              | 見出しごとに PNG 保存                          |
| `ManualWait`   | `shot` 以外を受信                 | `Done`           | 残りの見出しを `note` へ記録                       | 撮影中止                                       |

#### 後片付けの判定（`run` の `finally`）

| 条件                                                    | 動作                                         | 結果                                           |
| :------------------------------------------------------ | :------------------------------------------- | :--------------------------------------------- |
| `uses_edit_mode` が偽、または `cleanup != "go_home"`    | 何もしない                                   | `cleanup_ok = None`                            |
| 上記以外で `go_home()` が成功                           | -                                            | `cleanup_ok = True`                            |
| 上記以外で `go_home()` が例外                           | ログへ警告、例外は握りつぶす                 | `cleanup_ok = False`、`cleanup_error` を設定   |

---

## 4. エラー処理・失敗契約

### 4.1 エラー分類と対処方針

| エラーコード / 例外型                         | エラーカテゴリ   | 発生・判定基準                                                         | 再試行上限         | 再試行安全条件                  | 終端ステータス                          | 利用者・運用者対応                                        | 副作用・データ保持契約                               |
| :-------------------------------------------- | :--------------- | :--------------------------------------------------------------------- | :----------------: | :------------------------------ | :-------------------------------------- | :-------------------------------------------------------- | :--------------------------------------------------- |
| `StepError`（`runner`）                       | 自動手順の失敗   | `Adapter.perform` が送出                                               | `max_retry`（既定 2） | `Adapter` の操作が冪等な場合 | `manual(fallback)` で続行               | 案内に従い手動で操作し、撮影合図を送る                    | 失敗画面を `*_fail.png` に保存                       |
| `KeyboardInterrupt`                           | 利用者による中断 | 実行中のキー割り込み                                                   | なし               | -                               | `aborted=True` で `RunResult` を返す    | 後片付けの結果（`cleanup_ok`）を確認する                  | 完了済み手順の画像と結果を保持                       |
| その他の例外（`Adapter` 内の `CdpError` 等）   | 想定外の失敗     | `StepError` 以外が `run` 内で発生                                      | なし               | -                               | 後片付け後に例外が伝播                  | 例外内容を確認し、保存済みの画像を使って再実行を判断する  | 画像は保持。`RunResult` は返らない                   |
| `cleanup_ok=False`                            | 後片付け失敗     | `go_home()` が例外                                                     | なし               | -                               | 結果へ記録し、警告ログを出力            | 排他が残っていないか、画面を手動で確認する                | 例外は握りつぶし、`cleanup_error` に保存             |
| `DbError`（`db`）                             | DB 利用エラー    | 複文、非 SELECT、設定不備、接続失敗、SQL 実行失敗                      | なし（呼び出し側）  | 読み取りのみで安全             | 例外を送出（ロールバック・クローズ済み） | メッセージの原因（設定、SQL、接続先）を確認する           | 更新なし。接続情報・SQL は例外に含めない             |
| `IndexError`（`check_select`）                | 入力不備         | 空文字または空白のみの SQL                                             | なし               | -                               | 例外を送出                              | 空でない SQL を渡す                                       | 更新なし                                             |
| `ImportError`（`query_rows`）                 | 依存不足         | `psycopg2` が未導入                                                    | なし               | -                               | 例外を送出                              | 依存を導入する（環境手順を参照）                          | 更新なし                                             |
| `ValueError`（`paste`）                       | 入力不備         | `src` と `dst` が同一パス                                              | なし               | -                               | 例外を送出                              | 別のパスを指定する                                        | 元ファイルを変更しない                               |
| `KeyError`（`paste`）                         | 入力不備         | シート `No.<case>` がない                                              | なし               | -                               | 例外を送出                              | シート名と `case` を確認する                              | `dst` は作成されない                                 |
| `CdpError`（`cdp`）                           | ブラウザ操作失敗 | Edge 未検出、接続失敗、要素未検出、待機・コマンドのタイムアウト、ブラウザ終了 | 呼び出し側 | 参照系の操作は安全        | 例外を送出（初期化中の失敗は `close` 済み） | 画面状態、Edge の遠隔デバッグ可否（ポリシー）を確認する | 初期化失敗時は Edge と一時プロファイルを後始末する  |

---

## 5. 機能テスト要件

### 5.1 機能テスト要件一覧

| 要件ID | 対象機能ID | 保証すべき振る舞い・条件                                                                                          | 検証観点            | 対応テストケース                         |
| :----- | :--------- | :---------------------------------------------------------------------------------------------------------------- | :------------------ | :--------------------------------------- |
| TR-001 | F-001      | 引数なしで終了コード 0 を返し、`--version` で版数を表示する                                                       | 正常                | テスト計画・結果報告書の作成後に対応付け |
| TR-002 | F-002、F-003 | 自動手順が `StepError` を `max_retry` 回まで再試行し、超過後は `manual(fallback)` へ移行して続行する            | 再試行 / 境界       | 同上                                     |
| TR-003 | F-003      | 自動の途中で `capture(i)` した見出しは再撮影せず、未撮影の見出しだけを撮影する                                    | 正常                | 同上                                     |
| TR-004 | F-004      | 撮影合図が `shot` 以外のとき、残りの見出しを `note` に記録して撮影を中止する                                      | 異常                | 同上                                     |
| TR-005 | F-002      | `KeyboardInterrupt` 時に `aborted=True` で結果を返し、後片付けを実行する                                          | 異常 / 保全         | 同上                                     |
| TR-006 | F-002      | `go_home()` 失敗時に `cleanup_ok=False` と `cleanup_error` を設定し、例外を伝播させない                           | 異常 / 保全         | 同上                                     |
| TR-007 | F-002      | 後片付け条件を満たさないシナリオで `go_home()` を呼ばず、`cleanup_ok` が `None` になる                            | 境界                | 同上                                     |
| TR-008 | F-005      | `safe_name` が禁止文字を `_` へ置換し、80 文字へ切り詰め、空なら `shot` を返す                                    | 境界                | 同上                                     |
| TR-009 | F-006      | `SELECT` / `WITH`（大文字小文字不問）を許可し、複文と SELECT 以外を `DbError` で拒否する                          | 正常 / 異常         | 同上                                     |
| TR-010 | F-007      | `[db]` と `[postgresql]` の両セクション、キー別名、既定値を読み、不備を `DbError` にする                          | 正常 / 異常         | 同上                                     |
| TR-011 | F-008      | 読み取り専用セッションで実行し、正常・異常のいずれでもロールバックとクローズを行い、値を文字列化して空白除去する  | 正常 / 保全         | 同上                                     |
| TR-012 | F-009      | `scaled_size` が最大 1000×470 に収め、拡大せず、最小 1 を保証する                                                 | 境界                | 同上                                     |
| TR-013 | F-010      | 入力と同一パスの出力を拒否し、見出しなし・画像なしを結果へ記録して続行し、元ファイルを変更しない                  | 異常 / 保全         | 同上                                     |
| TR-014 | F-011、F-012 | 記録ごとに PNG・HTML・JSON を連番で保存し、`shot` 以外で終了して保存した PNG を返す                             | 正常                | 同上                                     |
| TR-015 | F-013      | 初期化中の失敗時に Edge プロセスと一時プロファイルを残さない                                                      | 異常 / 保全         | 同上（実ブラウザを要するため手動検証）   |
| TR-016 | F-014      | 要素検索が空白・改行を無視し、`exact`、`within`、`index` に従って対象を選ぶ                                       | 正常 / 境界         | 同上（実ブラウザを要するため手動検証）   |

### 5.2 適用する品質ゲート

- **品質ゲートの正本**: [Pythonプロジェクトセットアップガイド](../setup/toml_project_setup.md)。環境・開発基盤仕様書（ゲートID付き）は未作成のため、作成後にゲートIDで置き換える。
- **適用するゲートID**: 未採番。静的解析・型検査・単体テストをすべて適用する（基本設計書 NFR-004 と同じ）。
- 本書には実行コマンドや合格基準を記載しない。

---

## 6. 作成完了チェック

- [x] `document_role`、`ssot_scope`、`status`、`owner`をFrontmatterへ設定した。
- [x] 対象機能一覧のIDと、契約・DTO・状態遷移・機能テスト要件のIDが対応している。
- [x] 呼び出し元・呼び出し先、同期方式、冪等性、外部副作用、公開範囲を記入した。
- [x] 外部公開する機能がないことを明記し、IF/API仕様書を作成しない理由を記入した。
- [x] 事前条件、事後条件、タイムアウト、キャンセル、ログを記入した（相関IDは手順番号と画像名で代替することを記入した）。
- [x] 入力・出力DTOの必須性、NULL可否、制約、異常時形式を記入した。
- [x] 初期状態、終端状態、未定義イベント、状態不変条件を記入した。
- [x] 例外型、再試行安全条件、利用者・運用者対応、データ保持契約を記入した。
- [x] 機能テスト要件ごとに検証観点を記入した。対応ケースIDはテスト計画・結果報告書の作成後に記入する。
- [x] 品質ゲートは参照のみとし、実行コマンド・合格基準・テストケースを本書へ再掲していない。
- [x] Mermaidのサンプル状態名・エラー名・閾値および未置換のプレースホルダが残っていない。

---

## 7. 既知の差異・課題（現行実装の観察）

本章は現行実装を読み取って確認した事項であり、仕様上の意図は未確認である。解消する場合は実装または本書を更新する。

| #   | 対象         | 事象                                                                                                                       | 影響                                                         |
| :-- | :----------- | :------------------------------------------------------------------------------------------------------------------------- | :----------------------------------------------------------- |
| 1   | `db`         | ~~`check_select("")` が `DbError` ではなく `IndexError` になる~~（Rev.1.3 で解消済み）                                     | 解消済み                                                     |
| 2   | `db`         | 文字列リテラル内の `;` を複文として拒否する                                                                                | 正当な SELECT が拒否される場合がある（安全側の誤検知）       |
| 3   | `db`         | `psycopg2` を `check_select` より前に読み込む                                                                              | 未導入環境では、SQL 不正より先に `ImportError` になる        |
| 4   | `runner`     | `StepResult.status` に `failed` を設定する経路がない                                                                       | 自動失敗後に手動で完了した手順も `done` になる               |
| 5   | `runner`     | `StepError` 以外の例外では `RunResult` が返らない                                                                          | 後片付け結果が呼び出し元から参照できない                     |
| 6   | `runner`     | `RunResult.images_by_heading` の引数 `scenario` を使っていない                                                             | 引数を渡しても動作は変わらない                               |
| 7   | `runner`     | モジュール docstring が `browser.py` を参照している                                                                        | 実際の操作実装は `cdp.py` と利用側の `Adapter` 実装          |

---

## 8. 改訂履歴 (Change Log)

| 版数    | 改訂日     | 変更者            | 変更内容・変更理由 (Why)   |
| :------ | :--------- | :---------------- | :------------------------- |
| Rev.1.0 | 2026-12-11 | evikit 開発チーム | 新規作成（初版制定）       |
| Rev.1.1 | 2026-12-14 | evikit 開発チーム | F-014 に CDP のメッセージ形式、使用する命令、ページ内スクリプトを追記し、公式リファレンスへの参照を追加 |
| Rev.1.2 | 2026-12-27 | evikit 開発チーム | `evikit.report`（F-015〜F-018）の関数契約を追記 |
| Rev.1.3 | 2027-01-02 | evikit 開発チーム | Issue #23 P1 対応（H-1 タイムアウト変換、H-2 リトライ時画像リセット・`max_retry` 検証、H-3 未撮影抽出・`incomplete`、H-5 `db` 境界条件・`schema` 検証・`cur.description` ガード）を反映 |
