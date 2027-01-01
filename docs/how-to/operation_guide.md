---
title: "evikit 基本運用手順書"
document_type: "operation_procedure"
document_role: "procedure"
ssot_scope: "operation"
status: "approved"
version: "1.1"
created_at: "2026-12-11"
updated_at: "2026-12-27"
author: "evikit 開発チーム"
owner: "evikit 開発チーム"
purpose: "evikit の基本セットアップ・実行手順と、実行中の異常・中断時の対応手順を簡潔に定義するため"
related_documents:
  - "ドキュメントガバナンス（相対パス: ../README.md）"
  - "evikit 基本設計書（相対パス: ../design/EVIKIT-BD-001_基本設計書.md）"
  - "evikit 詳細設計書（相対パス: ../design/EVIKIT-DD-001_詳細設計書.md）"
  - "evikit データ構造仕様書（相対パス: ../design/EVIKIT-DS-001_データ構造仕様書.md）"
  - "Python プロジェクト環境構築手順書（相対パス: ../setup/python_setup.md）"
---

# 運用手順書
**evikit セットアップ・実行・異常時対応の基本手順**

---

## 1. 目的・対象範囲

- **目的**: `evikit` を用いた環境準備、画面構造調査、半自動シナリオ実行、Excel 証跡貼付の基本操作と異常時の対処を明確にする。
- **対象**: `evikit` CLI および Python モジュール（`cdp`, `probe`, `runner`, `db`, `evidence`, `report`）。
- **対象外**: 個別業務システム固有の画面操作・業務 SQL・運用時間帯の排他ルール。
- **実施タイミング**: 試験準備時・試験実施時・証跡作成時。

## 2. 前提条件・注意事項

- **実行者・必要権限**: 試験実施者または開発者（対象ブラウザ起動権限、参照 DB への読み取り権限）。
- **事前確認**: Python 3.10 以上および `uv` が導入済みであること。DB 照会を行う場合は所定の接続設定ファイルが配置されていること。
- **停止・中断条件**: 自動実行の継続が困難な場合、または編集モード中の異常発生時は `Ctrl+C` で中断し、後片付けの結果を確認する。
- **安全上の注意**:
  - DB 照会の接続設定ファイルやパスワード・接続情報をログや共有資料へ出力しない。
  - `evidence.paste()` 実行時は、入力元の Excel ファイルと出力先パスを必ず分ける（同一パス上書きは拒否される）。
  - 証跡画像や画面調査出力には試験対象画面の内容が含まれるため、リポジトリへコミットしない。

## 3. 手順

| No. | 操作・確認内容 | 期待結果 | 異常時の対応 |
| :--- | :--- | :--- | :--- |
| 1 | `uv sync --extra dev` で依存環境を同期し、`uv run --no-sync evikit --help` を実行する | ヘルプメッセージが表示され終了コード 0 で終了する | Python バージョン（3.10+）と `uv.lock` の整合性を確認する |
| 2 | 画面構造調査（`probe.run_probe`）を実行し、対象画面で `F9` を押して記録、完了後 `Enter` で終了する | 出力ディレクトリに `.png` / `.html` / `.json` が連番で保存される | 要素が取得できない場合は iframe / Shadow DOM の制約対象外か確認する |
| 3 | 事前確認として `db.query_rows` を実行する（`SELECT` / `WITH` 単一文のみ） | 読み取り専用セッションで結果行が返り、終了時に自動ロールバックされる | `DbError` 発生時は SQL が単一の `SELECT`/`WITH` 文か、設定ファイルの必須項目が揃っているか確認する |
| 4 | `runner.run` でシナリオを実行する | 自動手順が実行され、失敗時はリトライ後に `manual(fallback)` へ切り替わり進行する | `cleanup_ok=False` が返った場合は手動で対象画面の「ホームに戻る」操作を実施し排他を解除する |
| 5 | 必要に応じて `report.write_report` で実行結果（`RunResult`）を保存する | 指定ディレクトリに `result.json` / `記録.md` / `issues.txt` が UTF-8（BOM なし）・LF で出力される | `issues.txt` に中断・後片付け失敗・手動フォールバックが出ていないか確認し、再実行または手動解除を行う |
| 6 | `evidence.paste` で撮影画像を別名の Excel ファイルへ貼り付ける | 指定見出しの下に画像が配置され、`PasteResult` に未配置見出しの有無が返る | `missing_heading` が空でない場合は対象シートの見出し文字列（`【手順n】...`）を照合する |

## 4. 関連文書

- **環境・開発基盤仕様**: [python_setup.md](../setup/python_setup.md)
- **設計書**: [EVIKIT-BD-001_基本設計書.md](../design/EVIKIT-BD-001_基本設計書.md) / [EVIKIT-DD-001_詳細設計書.md](../design/EVIKIT-DD-001_詳細設計書.md) / [EVIKIT-DS-001_データ構造仕様書.md](../design/EVIKIT-DS-001_データ構造仕様書.md)

## 5. 作成完了チェック

- [x] `document_role`、`ssot_scope`、`status`、`owner` を Frontmatter へ設定した。
- [x] 目的、対象範囲、対象外、実施タイミングを記入した。
- [x] 実行者、必要権限、事前確認、中断条件を記入した。
- [x] 各手順に操作内容、期待結果、異常時の対応を記入した。
- [x] 関連する正本文書への相対リンクを設定した。
- [x] 秘密情報そのもの、固定パス、利用者固有の認証情報を記載していない。

## 6. 改訂履歴 (Change Log)

| 版数    | 改訂日     | 変更者           | 変更内容・変更理由 (Why) |
| :------ | :--------- | :--------------- | :----------------------- |
| Rev.1.0 | 2026-12-11 | evikit 開発チーム | 新規作成（初版制定）     |
| Rev.1.1 | 2026-12-27 | evikit 開発チーム | `evikit.report`（`report.write_report`）の手順を追記 |
