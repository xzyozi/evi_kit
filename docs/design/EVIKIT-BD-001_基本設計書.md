---
title: "evikit 基本設計書"
document_type: "basic_design"
document_number: "EVIKIT-BD-001"
document_role: "normative"
ssot_scope: "system_architecture"
status: "approved"
version: "1.2"
created_at: "2026-12-10"
updated_at: "2026-12-27"
author: "evikit 開発チーム"
owner: "evikit 開発チーム"
purpose: "evikit 全体の目的・モジュール境界・疎結合アーキテクチャ方針を明記し、開発・拡張時の設計のブレを防ぐため"
related_documents:
  - "ドキュメントガバナンス（相対パス: ../README.md）"
  - "EVIKIT-DD-001 詳細設計書正本（相対パス: ./EVIKIT-DD-001_詳細設計書.md）"
  - "EVIKIT-DS-001 データ構造仕様書正本（相対パス: ./EVIKIT-DS-001_データ構造仕様書.md）"
  - "Pythonプロジェクトセットアップガイド（相対パス: ../setup/toml_project_setup.md）"
  - "Python環境構築手順書（相対パス: ../setup/python_setup.md）"
  - "Git Flowとブランチポリシー（相対パス: ../setup/git_flow_and_branch_policy.md）"
---

# evikit 基本設計書
**軽量・最小依存のエビデンス採取・半自動実行ツールキット アーキテクチャ定義**

---

## 1. 概要と基本方針

### 1.1 システム目的と対象範囲

`evikit` は、業務システム等の結合試験・運用確認における「事前確認〜半自動（自動＋手動フォールバック）の操作実行・画面採取〜Excel証跡貼付」を一貫して支援する汎用ツールキットである。

- **対象範囲**: 業務固有の画面遷移や業務ロジックに依存しない汎用基盤（ブラウザ操作、画面構造調査、シナリオ実行制御、読み取り専用DB照会、Excel画像貼付、CLI基盤）。
- **対象外範囲**: 特定案件・特定業務画面に固有の画面遷移ロジック、業務DBテーブル定義、個別試験データ。
- **利用者・外部システム**: 試験実施者・開発者（CLI / Pythonライブラリ利用）、対象Webブラウザ（Microsoft Edge / CDP）、参照先データベース（PostgreSQL等）、証跡出力先（Excelブック `.xlsx`）。
- **前提・制約**:
  - ブラウザ操作（`cdp`）は専用プロファイルで起動し、利用者の普段のプロファイルには触れない。
  - `cdp` の要素検索は iframe / Shadow DOM 内部およびブラウザ標準ダイアログ（`alert`, `confirm`）を対象外とする。
  - 入力元の Excel ファイルおよび本番データは非破壊で扱う。
- **主要な非機能要件**:

| ID      | 区分       | 要件                                           | 目標値・基準                                     | 測定方法・確認先           | 正本                                                       |
| :------ | :--------- | :--------------------------------------------- | :----------------------------------------------- | :------------------------- | :--------------------------------------------------------- |
| NFR-001 | 安全性     | DB 照会の読み取り専用強制と非破壊              | `SELECT` / `WITH` 単一文のみ許可・終了時ロールバック | ユニットテスト (`pytest`)  | 本書 3.2 節                                                |
| NFR-002 | 安全性     | 証跡 Excel 貼付時の元ファイル非破壊            | 入力と同一パスへの上書きを拒否                   | コード検証・テスト         | 本書 3.2 節                                                |
| NFR-003 | 可用性     | 自動実行失敗時の人手フォールバックと後片付け   | リトライ超過時は手動へ遷移、中断時も後片付け実行 | ユニットテスト (`runner`)  | 本書 3.2 節                                                |
| NFR-004 | 保守性     | 静的解析・型安全・テストによる品質ゲート       | Ruff / Mypy / Pytest 全通過                      | `.github/ci.sh` 実行結果   | [toml_project_setup.md](../setup/toml_project_setup.md)    |

### 1.2 アーキテクチャ基本原則と課題解決

| #    | 課題・ボトルネック                         | 優先度 | 解決方針・選定技術                                | 選定理由・トレードオフ                                         | 担当コンポーネント | 関連文書 |
| :--- | :----------------------------------------- | :----: | :------------------------------------------------ | :------------------------------------------------------------- | :----------------- | :------- |
| 1    | 完全自動化の維持コストが高い               | 高     | 自動失敗時のリトライ＋手動フォールバック (`runner`) | 完全自動化を強制せず、人が介入して試験を完走できる設計を採用   | `evikit.runner`    | 本書     |
| 2    | 業務固有ロジックと汎用処理の混在           | 高     | `Adapter` Protocol による操作実装の分離           | ブラウザ以外の操作対象（API・デスクトップ）にも差し替え可能    | `evikit.runner`    | 本書     |
| 3    | 重いブラウザ自動化フレームワークへの依存   | 中     | 標準ライブラリ＋WebSocket による軽量 CDP 実装     | 導入コストを抑えつつ、実マウスイベントによる操作を実現         | `evikit.cdp`       | 本書     |
| 4    | 試験中の DB 変更・元 Excel 破損リスク      | 高     | Read-Only セッション強制と別ファイル保存          | ツール起因の誤更新を構造的に防止                               | `evikit.db`, `evikit.evidence` | 本書 |

### 1.3 本書のSSOT範囲と文書境界

- **本書の正本範囲**: `system_architecture`。`evikit` 全体の目的、モジュール構成、責務境界、安全設計方針を定義する。
- **詳細設計との境界**: 個別関数の契約、DTO 詳細、状態遷移条件は詳細設計書（[EVIKIT-DD-001](./EVIKIT-DD-001_詳細設計書.md)）、保存ファイルの形式・配置・書き込み契約はデータ構造仕様書（[EVIKIT-DS-001](./EVIKIT-DS-001_データ構造仕様書.md)）を正本とする。
- **全体ルール**: 文書分類、Frontmatter、ライフサイクルは [`docs/README.md`](../README.md) を正本とする。

---

## 2. システム全体アーキテクチャとコンポーネント分離

### 2.1 全体構造とデータフロー

`evikit` は CLI / 利用側アプリケーションから呼び出され、シナリオ実行制御を中心に「ブラウザ操作・構造調査」「DB照会」「証跡貼付」を疎結合に連携させる。

```mermaid
flowchart TD
    User["利用者 / 業務固有スクリプト"] --> CLI["evikit.cli (CLI入口)"]
    User --> Runner["evikit.runner (実行制御)"]

    Runner --> Scenario["evikit.scenario (Step / Scenario)"]
    Runner --> Adapter["Adapter Protocol (操作抽象)"]
    Adapter --> CDP["evikit.cdp (Edge / CDP操作)"]
    User --> Probe["evikit.probe (画面構造調査)"]
    Probe --> CDP

    User --> DB["evikit.db (Read-Only DB照会)"]
    Runner -->|採取画像パス| Evidence["evikit.evidence (Excel貼付)"]
    Runner -->|RunResult| Report["evikit.report (実行結果テキスト出力)"]
```

### 2.2 コンポーネント責務マッピング

| コンポーネントID | コンポーネント名  | 担当領域・主要責務                                                 | 依存先 / 公開インターフェース                     | 関連文書 |
| :--------------- | :---------------- | :----------------------------------------------------------------- | :------------------------------------------------ | :------- |
| C-001            | `evikit.cli`      | CLI エントリーポイント (`evikit`)、サブコマンド振り分け            | `evikit.__version__` / `main()`                   | 本書     |
| C-002            | `evikit.scenario` | シナリオ (`Scenario`) および手順 (`Step`) のデータモデル定義       | 標準ライブラリのみ / `Scenario`, `Step`           | 本書     |
| C-003            | `evikit.runner`   | 自動・手動の実行制御、リトライ、手動フォールバック、後片付け保証   | `evikit.scenario` / `run()`, `Adapter`, `RunResult` | 本書   |
| C-004            | `evikit.cdp`      | Edge 起動、CDP (WebSocket) 通信、要素検索、クリック・キー監視      | `websockets` / `Browser`, `CdpError`              | 本書     |
| C-005            | `evikit.probe`    | F9 契機での画面キャプチャ・DOM HTML・操作要素 JSON サマリ保存      | `evikit.scenario` / `snapshot()`, `run_probe()`   | 本書     |
| C-006            | `evikit.db`       | DB 設定読込、`SELECT`/`WITH` 単一文検査、Read-Only 照会実行        | `psycopg2` (遅延読込) / `check_select()`, `query_rows()` | 本書 |
| C-007            | `evikit.evidence` | 見出し行検索、画像サイズ調整、別ファイルへの Excel 画像貼付        | `openpyxl`, `Pillow` / `paste()`, `PasteResult`   | 本書     |
| C-008            | `evikit.report`   | `RunResult` からの JSON・Markdown・要確認テキスト出力              | `evikit.runner` / `result_to_dict()`, `format_markdown()`, `format_issues_text()`, `write_report()` | 本書 |

---

## 3. 動作前提およびシステム境界

### 3.1 実行前提環境

- **対応OS**: Windows（Edge 自動起動を主対象）、macOS / Linux（ユニットテスト・非ブラウザモジュール・CI 実行）
- **ランタイム要件**: Python 3.10 以上（CI 標準: Python 3.12）
- **依存管理・パッケージマネージャーの正本**: `uv` および `pyproject.toml` / `uv.lock`（詳細は [toml_project_setup.md](../setup/toml_project_setup.md) を参照）
- **外部依存ツール**: Microsoft Edge（`evikit.cdp` 利用時）、PostgreSQL 互換 DB（`evikit.db` 利用時）
- **実行エントリポイント**: `evikit` CLI コマンド（`evikit.cli:main`）または Python モジュールインポート
- **品質目標・品質ゲート**: 静的解析（Ruff）・型検査（Mypy）・単体テスト（Pytest）の全通過をゲートとする（正本: [toml_project_setup.md](../setup/toml_project_setup.md)）

### 3.2 安全回路・システム境界方針

- **外部アクター・外部システム**: 利用者（試験実施者）、対象 Web アプリケーション（Edge）、参照 DB、Excel ブック。
- **入出力と信頼境界**: DB 照会入力は `check_select()` により `SELECT` / `WITH` の単一文に限定し、セミコロンを含む複文を拒否する。
- **タイムアウトと再試行制御**: `runner.run()` の自動手順は `max_retry`（既定 2 回）を上限として再試行し、失敗時は手動モード（`manual(fallback)`）へ遷移して無限ループを防ぐ。`cdp` は既定 15 秒のタイムアウトを持つ。
- **失敗時保全契約**:
  - `runner.run()` は編集モードのシナリオで、終了時（正常終了・`KeyboardInterrupt` による中断・例外）に後片付け（`go_home`）を試行し、失敗時は `cleanup_ok=False` として利用者へ通知する。自動手順の失敗は手動フォールバックで続行し、手順単位では後片付けしない。
  - `evidence.paste()` は入力ファイルと出力ファイルが同一パスの場合にエラーとし、元ファイルを上書きしない。
- **機密情報・監査ログ方針**: DB 接続情報（`db.ini`）のパスワード等はログや例外メッセージへ出力しない。

---

## 4. 基本設計における変更管理方針

- **拡張時のルール**:
  - 業務固有の画面操作・DB クエリは `evikit` コアへ直接混入させず、`Adapter` 実装や呼び出し側スクリプトへ分離する。
  - コアモジュールは引き続き最小依存（不要な外部ライブラリのトップレベル依存追加を避ける）を維持する。
- **仕様の決定権 (SSOT)**: 基本設計方針は本書を正本とし、文書全体の分類・ライフサイクルは [`docs/README.md`](../README.md) を参照する。
- **変更影響の確認方法**: 設計変更時は `python3 .github/scripts/validate_docs.py docs README.md` および `bash .github/ci.sh` の通過を確認する。

---

## 5. 作成完了チェック

- [x] 対象範囲・対象外範囲・利用者・前提を記入した。
- [x] 主要な非機能要件を表に記入し、各要件に目標値・測定方法・正本を設定した（品質ゲートは参照のみ）。
- [x] `document_role`、`ssot_scope`、`status`、`owner` を Frontmatter へ設定した。
- [x] 課題ごとに優先度、選定理由、トレードオフ、担当、関連文書を記入した。
- [x] Mermaid 図のサンプル名・仮ラベルを実際の構成へ置換した。
- [x] 全コンポーネントの責務、依存方向、公開インターフェースを記入した。
- [x] 実行環境、依存管理の正本、品質目標と品質ゲートの参照先を記入した。
- [x] 外部システム、信頼境界、失敗時保全を記入した。
- [x] 未置換の `[ ... ]`、`YYYY-MM-DD`、サンプル固有名が残っていない。

---

## 6. 改訂履歴 (Change Log)

| 版数    | 改訂日     | 変更者           | 変更内容・変更理由 (Why) |
| :------ | :--------- | :--------------- | :----------------------- |
| Rev.1.0 | 2026-12-10 | evikit 開発チーム | 新規作成（初版制定）     |
| Rev.1.1 | 2026-12-11 | evikit 開発チーム | DD・DS の作成に伴い参照先を追加。後片付けの記述を実装（終了時に実行）に合わせて修正 |
| Rev.1.2 | 2026-12-27 | evikit 開発チーム | 実行結果テキスト出力モジュール `evikit.report`（C-008）を追加 |
