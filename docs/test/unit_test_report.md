---
title: "evikit 単体テスト計画・結果報告書"
document_type: "test_plan_report"
document_role: "evidence"
ssot_scope: "test_evidence"
status: "approved"
version: "1.1"
created_at: "2026-12-11"
updated_at: "2026-12-27"
author: "evikit 開発チーム"
owner: "evikit 開発チーム"
purpose: "evikit コアモジュールの単体テスト対象・実施結果・未実施範囲の記録を残すため"
related_documents:
  - "ドキュメントガバナンス（相対パス: ../README.md）"
  - "evikit 基本設計書（相対パス: ../design/EVIKIT-BD-001_基本設計書.md）"
  - "evikit 詳細設計書（相対パス: ../design/EVIKIT-DD-001_詳細設計書.md）"
  - "Python プロジェクトセットアップガイド（相対パス: ../setup/toml_project_setup.md）"
---

# テスト計画・結果報告書
**evikit コアモジュール単体テスト**

---

## 1. 目的・対象範囲

- **目的**: `evikit` の公開インターフェース・安全設計不変条件（DB 読み取り専用検査、手動フォールバック、後片付け保証、画面調査出力）の正常系・異常系振る舞いを検証する。
- **テスト対象**: `evikit.__init__`, `evikit.cli`, `evikit.scenario`, `evikit.db`, `evikit.probe`, `evikit.runner`, `evikit.report`。
- **対象外**: 実ブラウザを起動する `evikit.cdp`、および `openpyxl` / `Pillow` を必須とする `evikit.evidence` の実ファイル描画確認。
- **関連する設計**: [EVIKIT-BD-001_基本設計書.md](../design/EVIKIT-BD-001_基本設計書.md) / [EVIKIT-DD-001_詳細設計書.md](../design/EVIKIT-DD-001_詳細設計書.md)

## 2. テスト戦略・合格基準

- [x] 回帰テスト
- [x] 単体テスト（モック・スタブ利用）

- **選択理由**: 外部 DB（PostgreSQL）や Microsoft Edge に依存しない環境（ローカル・CI）で高速かつ再現性高くコアロジックを検証するため。
- **合格基準**: `bash .github/ci.sh`（Ruff / Mypy / Pytest）がエラー 0 件・全テストケース Pass で終了すること。
- **適用する品質ゲート**: [toml_project_setup.md](../setup/toml_project_setup.md)（`.github/ci.sh` による品質ゲート）
- **使用する証跡**: Pytest 実行結果および `--cov=evikit` カバレッジ出力、GitHub Actions 実行結果。

## 3. テスト環境・前提条件

- **環境**: Python 3.12（macOS ローカルおよび GitHub Actions `ubuntu-latest`）
- **テストデータ**: テスト内で `tmp_path` に一時生成する設定ファイル・ダミー画像・モックレスポンス（実機設定や秘密情報は不使用）。
- **前提条件**: `uv sync --extra dev` により開発用依存関係が同期済みであること。
- **実行方法**: `bash .github/ci.sh` または `uv run --no-sync pytest --cov=evikit --cov-report=term-missing`

## 4. テストケース

| ケースID | 対象・条件 | 入力・操作 | 期待結果 | 実績結果 | 判定 | 証跡 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| TC-001 | パッケージ・CLI | `evikit.__version__` / `cli.main([])` | バージョン `"0.1.0"`、終了コード `0` | 期待通り | Pass | `tests/test_evikit.py` |
| TC-002 | DB SQL 検査 | `check_select()` に `SELECT`/`WITH`・複文・`DELETE` を入力 | `SELECT`/`WITH` 単一文のみ許可、他は `DbError` | 期待通り | Pass | `tests/test_evikit.py` |
| TC-003 | DB 設定読込 | `read_config()` に `[db]` / `[postgresql]` / 不正 ini を入力 | 正常読込および不足・不在時の `DbError` 送出 | 期待通り | Pass | `tests/test_evikit.py` |
| TC-004 | DB 照会（モック） | `query_rows()` をモック `psycopg2` で実行 | `readonly=True`, `autocommit=False`, `rollback` 実行 | 期待通り | Pass | `tests/test_evikit.py` |
| TC-005 | 画面調査記録 | `run_probe()` にモックアダプタを渡す | `.png` / `.html` / `.json` 保存とサマリ出力 | 期待通り | Pass | `tests/test_evikit.py` |
| TC-006 | 半自動実行・後片付け | `runner.run()` で途中撮影・リトライ失敗・`KeyboardInterrupt` を発生 | `manual(fallback)` 遷移、中断時も `go_home` 試行 | 期待通り | Pass | `tests/test_evikit.py` |
| TC-007 | 結果辞書変換（画像非読込） | `result_to_dict()` に未存在の画像パスを渡す | 画像を開かずパス文字列のみを直列化 | 期待通り | Pass | `tests/test_report.py` |
| TC-008 | 全体状態・問題なし抽出 | 正常完了・後片付け対象外の `RunResult` を整形 | `status="done"`、`issues.txt` に `問題なし` 出力 | 期待通り | Pass | `tests/test_report.py` |
| TC-009 | 手動フォールバック整形 | `manual(fallback)`・改行/`\|` を含む備考を整形 | `status="fallback"`、表崩れ防止と要確認 1 件抽出 | 期待通り | Pass | `tests/test_report.py` |
| TC-010 | 中断・失敗・後片付け失敗 | `aborted=True`、`cleanup_ok=False`、`status="failed"` を入力 | `status="aborted"`（優先）、全 3 項目を抽出 | 期待通り | Pass | `tests/test_report.py` |
| TC-011 | 失敗手順の状態判定 | 手順 1 件が `status="failed"` の結果を変換 | `status="failed"` を返す | 期待通り | Pass | `tests/test_report.py` |
| TC-012 | レポートファイル保存 | `write_report()` で一時ディレクトリへ保存 | `result.json` / `記録.md` / `issues.txt` が UTF-8（BOM なし）・LF・末尾改行あり | 期待通り | Pass | `tests/test_report.py` |

## 5. 実施結果

| 実行ID | 実行日 | 実行者・実行環境 | 実行方法 | 結果概要 | 証跡 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| RUN-001 | 2026-12-11 | evikit 開発チーム (macOS / Python 3.12) | `bash .github/ci.sh` | 12 passed（全体カバレッジ 47%、対象コアモジュール 91%〜100%） | `tests/test_evikit.py` / `tests/test_sample.py` |
| RUN-002 | 2026-12-27 | evikit 開発チーム (macOS / Python 3.12) | `bash .github/ci.sh` | 18 passed（全体カバレッジ 52%、`report.py` 98%） | `tests/test_evikit.py` / `tests/test_report.py` / `tests/test_sample.py` |

- **総合判定**: 合格
- **判定理由**: 対象範囲とした全 18 ケースが Pass し、Ruff・Mypy を含む品質ゲートをすべて満たしているため。

## 6. 未実施・対象外・テスト差異

| ID | 対象項目 | 状態 | 理由・標準との差異 | 影響・リスク | 代替確認・対応 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| EX-001 | `evikit.cdp` 実ブラウザ操作 | 対象外 | CI 上に Microsoft Edge 実機環境が存在しないため | CDP 実通信・JS 注入の回帰は単体テストで検知不可 | Windows 実機環境での結合確認時に別途検証する |
| EX-002 | `evikit.evidence` Excel 貼付 | 未実施 | 開発・CI 依存に `openpyxl` / `Pillow` をまだ含めていないため | Excel 書込・リサイズ処理の単体カバレッジ 0% | 依存追加またはモック導入時にテストを追加する |

## 7. 関連文書

- **設計書**: [EVIKIT-BD-001_基本設計書.md](../design/EVIKIT-BD-001_基本設計書.md) / [EVIKIT-DD-001_詳細設計書.md](../design/EVIKIT-DD-001_詳細設計書.md)

## 8. 改訂履歴 (Change Log)

| 版数    | 改訂日     | 変更者           | 変更内容・変更理由 (Why) |
| :------ | :--------- | :--------------- | :----------------------- |
| Rev.1.0 | 2026-12-11 | evikit 開発チーム | 新規作成（初版制定）     |
| Rev.1.1 | 2026-12-27 | evikit 開発チーム | `evikit.report` の単体テスト（TC-007〜TC-012）と RUN-002 結果を反映 |
