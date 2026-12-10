# エビデンスツールの汎用部分の洗い出し

作成日: 2026-12-10
対象: `kyc\tools\evidence-tool\evidence_tool\`（コードは読み取りのみ。移動やコピーはしていない）

## 結論

業務（混雑管理の画面と DB）に依存しない部分は、次の4層に分けられる。層ごとに、そのまま切り出せるものと、小さな修正（定数やパスの引数化）で切り出せるものがある。

| 層                      | 汎用で切り出せるもの                                                       | 業務依存で残すもの                                         |
| ----------------------- | -------------------------------------------------------------------------- | ---------------------------------------------------------- |
| 1. ブラウザ操作         | `cdp.py` 全体、`probe.py`                                                  | `browser.py` の `open_diagram`、`go_home`                  |
| 2. 対話セッションと操作 | `session.py` のサーバ、コマンド `c_*`、マクロ展開                          | `c_open_diagram`、`c_home`、`c_close` の中身、`DRAWN_JS`   |
| 3. シナリオ実行         | `runner.py`、`scenario.py` の読込・検証・置換                              | `BUILTIN`、`derive_inputs`、`required_inputs` の混雑番号   |
| 4. データ確認と貼り付け | `db.py` の SELECT 検査、`precheck.py` の判定エンジン、`evidence.py` の貼付 | `builtin_checks`、`build_context`、`equipment.py`、`wait-calc` |

## 1. そのまま使える部分

### `cdp.py`（ブラウザ操作の基盤）

- Edge を専用プロファイルで起動し、CDP（WebSocket）で操作する。普段のプロファイルには触れない。
- `click_text`（表示文字で探す、空白と改行を無視、最も内側の要素）、`click_css`、`click_row`、`wait_text`、`wait_until`、`is_visible`、`screenshot`、`press_key`。
- F9（撮影）と F10（次へ）のキー監視（`KEY_HOOK`）。
- 業務の文字列は含まない。
- 切り出し時の修正:
  - `VIEWPORT = (1680, 1050)` を、コンストラクタの引数にする。
  - `FIND_JS` の既定セレクタに `mat-radio-button` がある。Angular Material 前提なので、既定に残すか、設定で渡すかを決める。
  - `click_row` は「行内のラジオボタンを押す」動きに固定されている。名前を `click_row_radio` にするか、押す対象を引数にする。
- 既知の制約（コード内に明記）: iframe と Shadow DOM の中は探せない。ブラウザ標準のダイアログ（alert、confirm）は扱わない。

### `probe.py`（画面の記録）

- 操作できる要素の一覧、HTML、画像を、F9 のたびに保存する。業務に依存しない。`Step` を import しているので、`wait_user` 用の最小の型に置き換える。

### `session.py` のうち汎用の部分

- 1つのブラウザを起動したまま、`127.0.0.1` の HTTP で JSON のコマンドを受ける仕組み（`serve`、`send`）。
- 汎用のコマンド: `text`、`snapshot`、`shot`、`visible`、`click`（`count` 付き）、`css`、`row`、`type`、`key`、`wait`、`wait_gone`、`mouse`、`drag`。
- マクロ（`expand_macro`、`run_macro`）: `${変数}` の置換、`"if": "変数名"`、`optional`。業務の語は含まない。
- 起動中のセッションの記録（`.sessions\<port>.json`）と、同じ番号の二重起動の拒否。
- 注意: このサーバは認証がなく、`127.0.0.1` に届くプロセスなら誰でもコマンドを送れる。共用 PC では、利用範囲を確認する。

### `runner.py`（シナリオの実行）

- 手順ごとの自動／手動の切り替え、自動の再試行（既定2回）、失敗したら手動へ切り替え、失敗時の画面を `_fail` として保存、中断時も後片付けを実行。
- `Adapter`（`perform`、`wait_user`、`screenshot`、`go_home`）は Protocol なので、ブラウザ以外（デスクトップ、API）の実装も差し込める。
- 切り出し時の修正:
  - 後片付けは `uses_edit_mode and cleanup == "go_home"` に固定。`cleanup` を「Adapter のメソッド名」として一般化する。
  - 保存先 `No.{case}` を、命名規則の引数にする。

### `scenario.py` のうち汎用の部分

- TOML の読込、`Step`、`Precheck`、`Scenario`、`validate`、`{名前}` の置換（`apply_inputs`）、`strict` による未解決の検出。
- `Step.shots`（1手順に複数の撮影の見出し）。

### `db.py`（読み取り専用の DB 接続）

- `check_select`: SELECT／WITH の単一の文だけを許可。
- 読み取り専用のセッション、終了時のロールバック、`[db]` と `[postgresql]` の両形式の読込。
- 切り出し時の修正: `CONFIG = KYC / "config/db.ini"` は、`parents[3]` で固定されている。パスを引数または環境変数にする。`search_path` の組み立ても、スキーマ名を引数にする。

### `precheck.py` のうち汎用の部分

- 値の検査: `SAFE_VALUE`、`_quote`、`_quote_name`（SQL へ埋め込める文字を制限）。
- `render_sql`（`{名前}` の置換）。
- 判定の型: `expect` が `value`、`zero`、`no_rows`、`manual` の4種。`evaluate`、`run`、`can_start`、`format_report`。
- 切り出し時の修正: `build_context` が `keitozu_taiohyo`、`konzatsu_info` を直接引いている。コンテキストの組み立てを、差し込み式（関数）にする。

### `evidence.py`（xlsx への画像貼り付け）

- 元ファイルを変更せず、別ファイルに保存する（同じパスは拒否）。
- 見出し行を探し、その下に画像を貼る。画像は、幅と高さの上限に収める。
- 見つからない見出しと画像を、結果に返す。
- 切り出し時の修正（現在は固定）:
  - シート名 `No.{case}` → 引数にする。
  - 見出し列 B → 引数にする。
  - 見出しの正規表現 `^【手順\d+】` → 引数にする。
  - 画像の上限 1000×470 px → 引数にする（B〜F列の幅、見出し間隔25行を前提にした値）。

## 2. 業務依存（切り出さず、アプリ固有の層に残す）

| 場所                                             | 依存している内容                                                                              |
| ------------------------------------------------ | --------------------------------------------------------------------------------------------- |
| `browser.py` の `open_diagram`                   | 選択画面の操作の順序、「表示」「常時運用容量設定/常時運用系統設定」「閲覧モード」などの文言   |
| `browser.py` の `go_home`、`wait_text("ホームに戻る")` | 排他の解除（「ホームに戻る」→「はい」）                                                   |
| `session.py` の `DRAWN_JS`                       | 系統図の描画（`canvas.ol-unselectable`）の完了判定                                            |
| `session.py` の `c_open_diagram`、`c_home`、`c_close` | 上の業務の操作を呼ぶ                                                                     |
| `scenario.py` の `BUILTIN`、`derive_inputs`、`required_inputs` | 混雑管理番号、`target_time`、`deadline_time`、`keitozu_id` と `diagram` の関係         |
| `precheck.py` の `builtin_checks`、`build_context` | `system_status`、`haita_mng`、`keitozu_taiohyo`、`konzatsu_info` のテーブルと列             |
| `equipment.py`、`cli.py` の `list-equipment`、`wait-calc` | 設備と計算結果のテーブル                                                               |
| `macros\`、`scenarios\`、`inputs\`               | 試験番号（No.33〜35）と設備の値                                                               |

## 3. 切り出し時に必要になる構造の整理

1. `StepError` が `runner.py` にあり、`browser.py` が `runner` を import している。共通の `errors.py` へ移す。
2. `browser.py` の `perform` は、`click`、`wait_text` と、業務の `open_diagram`、`go_home` を同じ `if` 列で扱っている。汎用の操作表と、アプリ固有の操作の登録（名前 → 関数）に分ける。
3. `Session.run` は `getattr(self, f"c_{name}")` でコマンドを引く。アプリ固有のコマンドを登録する口（サブクラスまたは辞書）を作れば、`c_open_diagram`、`c_home` を外へ出せる。
4. `cli.py` の `cleanup` は、`python|msedge` の名前でプロセスを探して終了する。他のツールのプロセスを巻き込まないか、切り出し前に確認する。

## 4. 切り出し案（案のみ。作成はしていない）

```
evidence_core/                 汎用（業務の語を含まない）
  errors.py                    StepError、CdpError
  cdp.py                       Browser
  probe.py
  session.py                   Session、serve、send、マクロ
  scenario.py                  Step、Scenario、置換、検証
  runner.py                    run、Adapter
  readonly_db.py               check_select、query_rows（接続先は引数）
  precheck_engine.py           expect の判定、SQL の値の検査、レポート
  xlsx_paste.py                見出しの下へ画像を貼る（設定を引数にする）
evidence_tool/                 業務依存（今の名前を維持）
  app_browser.py               open_diagram、go_home
  app_precheck.py              builtin_checks、build_context
  equipment.py、cli.py
  macros/、scenarios/、inputs/
```

## 5. 確認したいこと

- 「汎用に使う」先は、この結合試験の別の画面や別の機能か、別案件か。別案件なら、`DESIGN.md` と `README.md` に混ざっている顧客固有の記述（URL、系統図名）も分ける必要がある。
- 切り出しを実際に行うか。行う場合は、`tools\evidence-tool\` 内の新しいフォルダへ、コピーではなく移動でよいか。現状のテスト（`tests\`）が通ることを移動前後で確認する。
