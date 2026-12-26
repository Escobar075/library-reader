"""Sistema de migrações versionadas do banco SQLite usando `PRAGMA user_version`."""

import sqlite3
from collections.abc import Callable

from library_reader.config import DEFAULT_EPUB_FONT_SIZE

CURRENT_SCHEMA_VERSION: int = 4

_BASE_SCHEMA_STATEMENTS: tuple[str, ...] = (
    """
    CREATE TABLE IF NOT EXISTS books (
        book_id TEXT PRIMARY KEY,
        rel_path TEXT,
        last_abs_path TEXT,
        fingerprint TEXT,
        updated_at TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS progress (
        path TEXT PRIMARY KEY,
        page INTEGER NOT NULL,
        total_pages INTEGER NOT NULL DEFAULT 0
    )
    """,
    "CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS favorites (path TEXT PRIMARY KEY)",
    """
    CREATE TABLE IF NOT EXISTS notes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        path TEXT NOT NULL,
        page INTEGER NOT NULL,
        x REAL NOT NULL,
        y REAL NOT NULL,
        content TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS recent_books (
        book_id TEXT PRIMARY KEY,
        last_abs_path TEXT NOT NULL,
        title TEXT NOT NULL,
        last_opened_at TEXT NOT NULL
    )
    """,
    f"""
    CREATE TABLE IF NOT EXISTS book_preferences (
        scope_key TEXT PRIMARY KEY,
        double_page INTEGER NOT NULL DEFAULT 0,
        oriental_mode INTEGER NOT NULL DEFAULT 0,
        fit_mode TEXT NOT NULL DEFAULT 'fit_page',
        color_filter TEXT NOT NULL DEFAULT 'normal',
        continuous_scroll INTEGER NOT NULL DEFAULT 0,
        epub_font_size INTEGER NOT NULL DEFAULT {DEFAULT_EPUB_FONT_SIZE}
    )
    """,
)


def get_schema_version(conn: sqlite3.Connection) -> int:
    """Lê a versão atual do schema armazenada em `PRAGMA user_version`."""
    row = conn.execute("PRAGMA user_version").fetchone()
    return int(row[0]) if row is not None else 0


def _table_columns(conn: sqlite3.Connection, table_name: str) -> set[str]:
    return {row["name"] for row in conn.execute(f"PRAGMA table_info({table_name})").fetchall()}


def _migration_v1_base_and_legacy_fixes(conn: sqlite3.Connection) -> None:
    """v1: Garante tabelas base e migra bancos legados."""
    for statement in _BASE_SCHEMA_STATEMENTS:
        conn.execute(statement)

    if "id" not in _table_columns(conn, "notes"):
        conn.execute("ALTER TABLE notes RENAME TO notes_legacy")
        conn.execute(
            """
            CREATE TABLE notes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                path TEXT NOT NULL,
                page INTEGER NOT NULL,
                x REAL NOT NULL,
                y REAL NOT NULL,
                content TEXT NOT NULL
            )
            """
        )
        conn.execute(
            "INSERT INTO notes (path, page, x, y, content) "
            "SELECT path, page, x, y, content FROM notes_legacy"
        )
        conn.execute("DROP TABLE notes_legacy")

    if "total_pages" not in _table_columns(conn, "progress"):
        conn.execute("ALTER TABLE progress ADD COLUMN total_pages INTEGER NOT NULL DEFAULT 0")


def _migration_v2_epub_font_size(conn: sqlite3.Connection) -> None:
    """v2: Adiciona coluna `epub_font_size` em `book_preferences`."""
    if "epub_font_size" not in _table_columns(conn, "book_preferences"):
        conn.execute(
            "ALTER TABLE book_preferences "
            f"ADD COLUMN epub_font_size INTEGER NOT NULL DEFAULT {DEFAULT_EPUB_FONT_SIZE}"
        )


def _migration_v3_highlights_and_bookmarks(conn: sqlite3.Connection) -> None:
    """v3: Cria tabelas `highlights` e `bookmarks`."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS highlights (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            book_id TEXT NOT NULL,
            page INTEGER NOT NULL,
            x0 REAL NOT NULL,
            y0 REAL NOT NULL,
            x1 REAL NOT NULL,
            y1 REAL NOT NULL,
            color TEXT NOT NULL DEFAULT 'yellow',
            text TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        )
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_highlights_book_page ON highlights(book_id, page)")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS bookmarks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            book_id TEXT NOT NULL,
            page INTEGER NOT NULL,
            label TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            UNIQUE(book_id, page)
        )
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_bookmarks_book_page ON bookmarks(book_id, page)")


def _migration_v4_reading_sessions(conn: sqlite3.Connection) -> None:
    """v4: Cria tabela `reading_sessions` para estatísticas de tempo e ritmo de leitura."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS reading_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            book_id TEXT NOT NULL,
            started_at TEXT NOT NULL,
            ended_at TEXT NOT NULL,
            duration_seconds INTEGER NOT NULL DEFAULT 0,
            pages_read INTEGER NOT NULL DEFAULT 0
        )
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_sessions_book ON reading_sessions(book_id)")


_MIGRATIONS: tuple[tuple[int, Callable[[sqlite3.Connection], None]], ...] = (
    (1, _migration_v1_base_and_legacy_fixes),
    (2, _migration_v2_epub_font_size),
    (3, _migration_v3_highlights_and_bookmarks),
    (4, _migration_v4_reading_sessions),
)


def initialize_and_migrate(conn: sqlite3.Connection) -> int:
    """Aplica todas as migrações pendentes em ordem e atualiza `PRAGMA user_version`."""
    current = get_schema_version(conn)
    for target_version, migration_fn in _MIGRATIONS:
        if current < target_version:
            with conn:
                migration_fn(conn)
                conn.execute(f"PRAGMA user_version = {target_version}")
            current = target_version
    return current
