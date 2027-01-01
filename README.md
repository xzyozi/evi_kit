# evikit

軽量・最小依存で「事前確認〜半自動（自動＋手動フォールバック）の実行〜Excel貼付」までを一貫して扱う Python ツールキットです。

## 特徴

- **半自動シナリオ実行 (`runner`)**: 自動手順の失敗時にリトライを行い、上限超過時は手動操作へフォールバックします。編集系シナリオでは中断・失敗時にも後片付けを実行します。
- **軽量ブラウザ操作 (`cdp`)**: Chrome DevTools Protocol (CDP / WebSocket) を用いて専用プロファイルで Edge を操作します。
- **画面構造調査 (`probe`)**: ユーザー操作と F9 キーによる記録で、画面キャプチャ・HTML・操作要素サマリ JSON を保存します。
- **読み取り専用 DB 照会 (`db`)**: `SELECT` / `WITH` の単一クエリのみを許可し、Read-Only セッション・終了時ロールバックを強制します。
- **証跡貼付 (`evidence`)**: 元の Excel ファイルを変更せず、見出し行を基準にリサイズした画像を別ファイルへ貼り付けます。
- **実行結果テキスト出力 (`report`)**: `RunResult` から `result.json` / `記録.md` / `issues.txt` を UTF-8（BOM なし）・LF で出力し、失敗・手動フォールバック等の要確認箇所を抽出します（画像バイナリは含めません）。

## ディレクトリ構成

```text
evi_kit/
├── src/evikit/
│   ├── __init__.py    # パッケージメタデータ
│   ├── cli.py         # CLI エントリーポイント (evikit)
│   ├── scenario.py    # Scenario / Step データモデル
│   ├── runner.py      # 半自動シナリオ実行・Adapter プロトコル
│   ├── cdp.py         # Edge / CDP 操作基盤
│   ├── probe.py       # 画面構造調査 (DOM / 要素サマリ)
│   ├── db.py          # 読み取り専用 DB 照会
│   ├── evidence.py    # Excel エビデンス貼付
│   └── report.py      # 実行結果テキスト出力 (JSON / Markdown / 要確認抽出)
├── tests/             # pytest ユニットテスト
├── docs/              # 設計書・開発基盤ドキュメント
├── pyproject.toml     # パッケージ定義・Ruff / Mypy / Pytest 設定
└── .github/ci.sh      # プロジェクト CI 契約スクリプト
```

## セットアップと検証

開発用依存関係を含めて環境を構築するには `uv` を使用します。

```bash
uv sync --extra dev
```

CLI エントリーポイントの動作確認:

```bash
uv run --no-sync evikit --help
```

ローカルでの品質チェック（Ruff / Mypy / Pytest + カバレッジ）は次を実行します。

```bash
bash .github/ci.sh
```

ドキュメント検証および Mermaid 検証:

```bash
python3 .github/scripts/validate_docs.py docs README.md
node .github/scripts/validateMermaidMarkdown.mjs --all
```

## ドキュメント

- [ドキュメントガバナンス](docs/README.md)
- [evikit 基本設計書](docs/design/EVIKIT-BD-001_基本設計書.md)
- [Python プロジェクト環境構築手順書](docs/setup/python_setup.md)
- [Python プロジェクトセットアップガイド](docs/setup/toml_project_setup.md)
- [AI エージェント向け運用ルール](AGENTS.md)
