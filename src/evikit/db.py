"""結合DB（ハウスマシン1）への読み取り専用の問い合わせ。

- 接続情報は config\\db.ini（表示しない）。[db]（host, port, dbname, user, password, schema）または
  従来の [postgresql]（database）の形式を読む。
- 読み取り専用: セッションを read only にし、SELECT（または WITH）の単一の文だけを受け付け、
  終了時に必ずロールバックする。
"""

import configparser
from pathlib import Path
import re

CONFIG = Path("config/db.ini")
_LEADING_COMMENTS = re.compile(r"^(?:\s|--[^\n]*(?:\n|$)|/\*[\s\S]*?\*/)+")
_SELECT_OR_WITH = re.compile(r"^(select|with)\b", re.IGNORECASE)
_SCHEMA_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


class DbError(RuntimeError):
    pass


def check_select(sql: str) -> str:
    """SELECT（または WITH）の単一の文だけを許可する。"""
    s = sql.strip().rstrip(";").strip()
    if not s:
        raise DbError("SELECT 以外は実行できません")
    if ";" in s:
        raise DbError("複数の文は実行できません")
    head = _LEADING_COMMENTS.sub("", s)
    if not _SELECT_OR_WITH.match(head):
        raise DbError("SELECT 以外は実行できません")
    return s


def read_config(path: Path = CONFIG) -> dict:
    cp = configparser.RawConfigParser()  # パスワード中の % を、そのまま扱う
    if not cp.read(path, encoding="utf-8"):
        raise DbError("接続情報がありません: config\\db.ini")
    section = "db" if cp.has_section("db") else "postgresql"
    if not cp.has_section(section):
        raise DbError("db.ini に [db] または [postgresql] のセクションがありません")
    g = lambda *keys: next((cp.get(section, k) for k in keys if cp.has_option(section, k)), None)  # noqa: E731
    cfg = {
        "host": g("host"),
        "port": g("port") or "5432",
        "dbname": g("dbname", "database"),
        "user": g("user"),
        "password": g("password"),
        "schema": g("schema") or "public",
    }
    missing = [k for k in ("host", "dbname", "user", "password") if not cfg[k]]
    if missing:
        raise DbError(f"db.ini に項目がありません: {missing}")
    schema = cfg["schema"]
    if not isinstance(schema, str) or not _SCHEMA_NAME.match(schema):
        raise DbError("db.ini の schema が不正です")
    return cfg


def query_rows(sql: str, path: Path = CONFIG) -> list[dict]:
    """SELECT を実行して、行の辞書のリスト（値は文字列、NULL は空文字）を返す。"""
    import psycopg2

    sql = check_select(sql)
    cfg = read_config(path)
    try:
        conn = psycopg2.connect(
            host=cfg["host"],
            port=cfg["port"],
            dbname=cfg["dbname"],
            user=cfg["user"],
            password=cfg["password"],
            options=f"-c search_path={cfg['schema']}",
            connect_timeout=10,
        )
    except psycopg2.Error as e:
        raise DbError("DBに接続できません: " + type(e).__name__) from e
    try:
        conn.set_session(readonly=True, autocommit=False)
        with conn.cursor() as cur:
            cur.execute(sql)
            if cur.description is None:
                return []
            names = [d[0] for d in cur.description]
            # 固定長の文字列（char）は、後ろに空白が付くため、取り除く
            return [{n: ("" if v is None else str(v).strip()) for n, v in zip(names, row)} for row in cur.fetchall()]
    except psycopg2.Error as e:
        raise DbError("SQLの実行に失敗しました: " + type(e).__name__) from e
    finally:
        conn.rollback()
        conn.close()
