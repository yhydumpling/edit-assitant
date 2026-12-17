from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from typing import Any, Iterator

from app.config import DB_PATH, ensure_dirs

SCHEMA = """
CREATE TABLE IF NOT EXISTS books (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    filename TEXT NOT NULL,
    file_type TEXT NOT NULL,
    file_path TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'uploaded',
    total_chunks INTEGER NOT NULL DEFAULT 0,
    done_chunks INTEGER NOT NULL DEFAULT 0,
    page_count INTEGER NOT NULL DEFAULT 0,
    char_count INTEGER NOT NULL DEFAULT 0,
    profile_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS paragraphs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    book_id INTEGER NOT NULL,
    idx INTEGER NOT NULL,
    page INTEGER NOT NULL,
    line_no INTEGER NOT NULL,
    rev_line_no INTEGER NOT NULL,
    line_label TEXT NOT NULL,
    text TEXT NOT NULL,
    para_hash TEXT NOT NULL,
    bbox_json TEXT NOT NULL DEFAULT 'null'
);

CREATE TABLE IF NOT EXISTS issues (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    book_id INTEGER NOT NULL,
    para_idx INTEGER NOT NULL,
    page INTEGER NOT NULL,
    line_label TEXT NOT NULL,
    category TEXT NOT NULL,
    severity TEXT NOT NULL,
    wrong_text TEXT NOT NULL,
    suggest_text TEXT NOT NULL,
    reason TEXT NOT NULL,
    stage TEXT NOT NULL DEFAULT 'L1',
    source_url TEXT NOT NULL DEFAULT '',
    source_title TEXT NOT NULL DEFAULT '',
    source_excerpt TEXT NOT NULL DEFAULT '',
    diff_html TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending',
    manual_text TEXT NOT NULL DEFAULT '',
    context_fp TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS ignore_fingerprints (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    book_id INTEGER NOT NULL,
    context_fp TEXT NOT NULL,
    wrong_text TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(book_id, context_fp)
);

CREATE TABLE IF NOT EXISTS whitelist_terms (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scope TEXT NOT NULL, -- 'book' | 'global'
    book_id INTEGER NOT NULL DEFAULT 0,
    term TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(scope, book_id, term)
);

CREATE TABLE IF NOT EXISTS provenance_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    book_id INTEGER NOT NULL,
    issue_id INTEGER NOT NULL DEFAULT 0,
    claim_type TEXT NOT NULL,
    claim_text TEXT NOT NULL,
    decontextualized TEXT NOT NULL,
    route_source TEXT NOT NULL,
    source_url TEXT NOT NULL DEFAULT '',
    source_title TEXT NOT NULL DEFAULT '',
    official_excerpt TEXT NOT NULL DEFAULT '',
    verdict TEXT NOT NULL,
    verified_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS custom_templates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    file_type TEXT NOT NULL,
    template_path TEXT NOT NULL,
    example_path TEXT NOT NULL DEFAULT '',
    slots_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL
);
"""


def init_db(db_path=None) -> None:
    ensure_dirs()
    path = db_path or DB_PATH
    with sqlite3.connect(path) as conn:
        conn.executescript(SCHEMA)
        # 轻量平滑升级旧库字段（零迁移框架）
        cols = {r[1] for r in conn.execute("PRAGMA table_info(books)")}
        if "api_calls" not in cols:
            conn.execute("ALTER TABLE books ADD COLUMN api_calls INTEGER NOT NULL DEFAULT 0")
        if "total_tokens" not in cols:
            conn.execute("ALTER TABLE books ADD COLUMN total_tokens INTEGER NOT NULL DEFAULT 0")
        if "last_error" not in cols:
            conn.execute("ALTER TABLE books ADD COLUMN last_error TEXT NOT NULL DEFAULT ''")
        if "est_cost_rmb" not in cols:
            conn.execute("ALTER TABLE books ADD COLUMN est_cost_rmb REAL NOT NULL DEFAULT 0.0")
        issue_cols = {r[1] for r in conn.execute("PRAGMA table_info(issues)")}
        if "bbox_json" not in issue_cols:
            conn.execute("ALTER TABLE issues ADD COLUMN bbox_json TEXT NOT NULL DEFAULT 'null'")


@contextmanager
def get_conn(db_path=None) -> Iterator[sqlite3.Connection]:
    path = db_path or DB_PATH
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def now_iso() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def get_ignored_sets(conn: sqlite3.Connection, book_id: int) -> tuple[set[str], set[str]]:
    fps = {
        r["context_fp"]
        for r in conn.execute(
            "SELECT context_fp FROM ignore_fingerprints WHERE book_id = ?", (book_id,)
        )
    }
    terms = {
        r["term"]
        for r in conn.execute(
            "SELECT term FROM whitelist_terms WHERE scope = 'global' OR (scope = 'book' AND book_id = ?)",
            (book_id,),
        )
    }
    return fps, terms


def row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    d = dict(row)
    if "profile_json" in d:
        d["profile"] = json.loads(d["profile_json"] or "{}")
    return d
