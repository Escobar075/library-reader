"""Repositório SQLite com identificação portável, notas, marca-textos, bookmarks e preferências."""

import os
import sqlite3
from collections.abc import Iterable
from datetime import datetime, timezone
from typing import Any

from library_reader.config import DEFAULT_EPUB_FONT_SIZE
from library_reader.domain.enums import ColorFilter, FitMode, HighlightColor
from library_reader.domain.models import (
    BookmarkRecord,
    BookStats,
    GlobalReadingStats,
    HighlightRecord,
    NoteRecord,
    ProgressRecord,
    ReadingPreferences,
    RecentBookRecord,
)
from library_reader.infrastructure.fingerprint import (
    compute_file_fingerprint,
    compute_relative_path,
)
from library_reader.infrastructure.migrations import (
    get_schema_version,
    initialize_and_migrate,
)


class LibraryRepository:
    """Gerencia a persistência do leitor em SQLite com chaves portáveis."""

    def __init__(self, db_path: str) -> None:
        self._conn = sqlite3.connect(db_path)
        self._conn.row_factory = sqlite3.Row
        initialize_and_migrate(self._conn)

    def close(self) -> None:
        """Fecha a conexão com o banco de dados com segurança."""
        self._conn.close()

    def get_schema_version(self) -> int:
        """Retorna a versão atual do schema SQLite (`PRAGMA user_version`)."""
        return get_schema_version(self._conn)

    # -------------------------------------------------------------------------
    # Identificação Portável de Livros
    # -------------------------------------------------------------------------
    def resolve_book_id(self, abs_path: str, base_path: str = "") -> str:
        """Resolve ou cria uma chave portável para o livro, migrando registros legados."""
        norm_abs = os.path.abspath(abs_path) if abs_path else ""
        rel_path = compute_relative_path(norm_abs, base_path)
        fingerprint = compute_file_fingerprint(norm_abs)
        now_iso = datetime.now(timezone.utc).isoformat()

        existing = self._find_existing_book_id(norm_abs, fingerprint, rel_path)
        if existing is not None:
            with self._conn:
                self._conn.execute(
                    """
                    UPDATE books
                    SET rel_path = ?, last_abs_path = ?,
                        fingerprint = COALESCE(?, fingerprint), updated_at = ?
                    WHERE book_id = ?
                    """,
                    (rel_path, norm_abs, fingerprint, now_iso, existing),
                )
                self._conn.execute(
                    "UPDATE recent_books SET last_abs_path = ?, title = ? WHERE book_id = ?",
                    (norm_abs, os.path.basename(norm_abs), existing),
                )
            return existing

        book_id = f"fp:{fingerprint}" if fingerprint else f"rel:{rel_path}"
        with self._conn:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO books
                (book_id, rel_path, last_abs_path, fingerprint, updated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (book_id, rel_path, norm_abs, fingerprint, now_iso),
            )
            self._migrate_legacy_key_references(norm_abs, book_id)

        return book_id

    def _find_existing_book_id(
        self, norm_abs: str, fingerprint: str | None, rel_path: str
    ) -> str | None:
        queries = [
            ("SELECT book_id FROM books WHERE last_abs_path = ?", norm_abs),
            ("SELECT book_id FROM books WHERE fingerprint = ?", fingerprint),
            ("SELECT book_id FROM books WHERE rel_path = ?", rel_path),
        ]
        for sql, param in queries:
            if not param:
                continue
            row = self._conn.execute(sql, (param,)).fetchone()
            if row is not None:
                return str(row["book_id"])
        return None

    def _migrate_legacy_key_references(self, legacy_abs_path: str, new_book_id: str) -> None:
        if not legacy_abs_path or legacy_abs_path == new_book_id:
            return
        self._conn.execute(
            "UPDATE OR IGNORE progress SET path = ? WHERE path = ?",
            (new_book_id, legacy_abs_path),
        )
        self._conn.execute("DELETE FROM progress WHERE path = ?", (legacy_abs_path,))
        self._conn.execute(
            "UPDATE OR IGNORE favorites SET path = ? WHERE path = ?",
            (new_book_id, legacy_abs_path),
        )
        self._conn.execute("DELETE FROM favorites WHERE path = ?", (legacy_abs_path,))
        self._conn.execute(
            "UPDATE notes SET path = ? WHERE path = ?", (new_book_id, legacy_abs_path)
        )

    def get_known_book_lookup_map(self) -> dict[str, str]:
        """Retorna mapa {caminho_absoluto_ou_relativo: book_id} para varredura thread-safe."""
        known: dict[str, str] = {}
        rows = self._conn.execute("SELECT book_id, last_abs_path, rel_path FROM books").fetchall()
        for row in rows:
            book_id = str(row["book_id"])
            if row["last_abs_path"]:
                known[os.path.abspath(str(row["last_abs_path"]))] = book_id
            if row["rel_path"]:
                known[str(row["rel_path"])] = book_id
        return known

    def get_all_progress_map(self) -> dict[str, ProgressRecord]:
        """Retorna {book_id: ProgressRecord} para cruzamento rápido na árvore."""
        rows = self._conn.execute("SELECT path, page, total_pages FROM progress").fetchall()
        return {
            str(r["path"]): ProgressRecord(
                book_id=str(r["path"]),
                page=int(r["page"]),
                total_pages=int(r["total_pages"]),
            )
            for r in rows
        }

    # -------------------------------------------------------------------------
    # Configurações Gerais
    # -------------------------------------------------------------------------
    def get_setting(self, key: str) -> str | None:
        row = self._conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return str(row["value"]) if row else None

    def set_setting(self, key: str, value: str) -> None:
        with self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                (key, value),
            )

    # -------------------------------------------------------------------------
    # Progresso de Leitura
    # -------------------------------------------------------------------------
    def get_progress(self, book_key: str) -> int:
        row = self._conn.execute("SELECT page FROM progress WHERE path = ?", (book_key,)).fetchone()
        return int(row["page"]) if row else 0

    def get_progress_record(self, book_key: str) -> ProgressRecord | None:
        row = self._conn.execute(
            "SELECT path, page, total_pages FROM progress WHERE path = ?", (book_key,)
        ).fetchone()
        if row is None:
            return None
        return ProgressRecord(
            book_id=str(row["path"]),
            page=int(row["page"]),
            total_pages=int(row["total_pages"]),
        )

    def save_progress(self, book_key: str, page: int, total_pages: int = 0) -> None:
        with self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO progress (path, page, total_pages) VALUES (?, ?, ?)",
                (book_key, page, total_pages),
            )

    # -------------------------------------------------------------------------
    # Favoritos
    # -------------------------------------------------------------------------
    def is_favorite(self, book_key: str) -> bool:
        row = self._conn.execute("SELECT 1 FROM favorites WHERE path = ?", (book_key,)).fetchone()
        return row is not None

    def toggle_favorite(self, book_key: str) -> bool:
        currently_fav = self.is_favorite(book_key)
        with self._conn:
            if currently_fav:
                self._conn.execute("DELETE FROM favorites WHERE path = ?", (book_key,))
                return False
            self._conn.execute("INSERT INTO favorites (path) VALUES (?)", (book_key,))
            return True

    def list_favorite_keys(self) -> list[str]:
        rows = self._conn.execute("SELECT path FROM favorites").fetchall()
        return [str(row["path"]) for row in rows]

    def list_favorite_paths(self) -> list[str]:
        rows = self._conn.execute(
            """
            SELECT COALESCE(b.last_abs_path, f.path) AS resolved_path
            FROM favorites f
            LEFT JOIN books b ON b.book_id = f.path
            """
        ).fetchall()
        return [str(row["resolved_path"]) for row in rows if row["resolved_path"]]

    # -------------------------------------------------------------------------
    # Histórico Recente ("Continuar Lendo")
    # -------------------------------------------------------------------------
    def record_recent_book(self, book_id: str, abs_path: str) -> None:
        now_iso = datetime.now(timezone.utc).isoformat()
        title = os.path.basename(abs_path)
        with self._conn:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO recent_books
                (book_id, last_abs_path, title, last_opened_at)
                VALUES (?, ?, ?, ?)
                """,
                (book_id, os.path.abspath(abs_path), title, now_iso),
            )

    def get_recent_books(self, limit: int = 5) -> list[RecentBookRecord]:
        rows = self._conn.execute(
            """
            SELECT book_id, last_abs_path, title, last_opened_at
            FROM recent_books
            ORDER BY last_opened_at DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        return [
            RecentBookRecord(
                book_id=str(r["book_id"]),
                last_abs_path=str(r["last_abs_path"]),
                title=str(r["title"]),
                last_opened_at=str(r["last_opened_at"]),
            )
            for r in rows
        ]

    # -------------------------------------------------------------------------
    # Preferências por Livro ou Categoria
    # -------------------------------------------------------------------------
    def save_preferences(self, scope_key: str, prefs: ReadingPreferences) -> None:
        with self._conn:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO book_preferences
                (scope_key, double_page, oriental_mode, fit_mode, color_filter,
                 continuous_scroll, epub_font_size)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    scope_key,
                    int(prefs.double_page_mode),
                    int(prefs.oriental_reading_mode),
                    prefs.fit_mode.value,
                    prefs.color_filter.value,
                    int(prefs.continuous_scroll_mode),
                    int(prefs.epub_font_size),
                ),
            )

    def get_preferences(self, book_id: str, category: str = "") -> ReadingPreferences | None:
        """Carrega preferências na ordem de prioridade: livro específico -> categoria."""
        candidate_keys = [f"book:{book_id}"]
        if category and category != "Tudo":
            candidate_keys.append(f"cat:{category.lower()}")

        for key in candidate_keys:
            row = self._conn.execute(
                """
                SELECT double_page, oriental_mode, fit_mode, color_filter,
                       continuous_scroll, epub_font_size
                FROM book_preferences
                WHERE scope_key = ?
                """,
                (key,),
            ).fetchone()
            if row is not None:
                return ReadingPreferences(
                    double_page_mode=bool(row["double_page"]),
                    oriental_reading_mode=bool(row["oriental_mode"]),
                    fit_mode=FitMode(str(row["fit_mode"])),
                    color_filter=ColorFilter(str(row["color_filter"])),
                    continuous_scroll_mode=bool(row["continuous_scroll"]),
                    epub_font_size=int(row["epub_font_size"] or DEFAULT_EPUB_FONT_SIZE),
                )
        return None

    # -------------------------------------------------------------------------
    # Anotações
    # -------------------------------------------------------------------------
    def add_note(self, book_key: str, page: int, rel_x: float, rel_y: float, content: str) -> int:
        with self._conn:
            cursor = self._conn.execute(
                "INSERT INTO notes (path, page, x, y, content) VALUES (?, ?, ?, ?, ?)",
                (book_key, page, rel_x, rel_y, content),
            )
            return int(cursor.lastrowid or 0)

    def update_note(self, note_id: int, content: str) -> None:
        with self._conn:
            self._conn.execute("UPDATE notes SET content = ? WHERE id = ?", (content, note_id))

    def delete_note(self, note_id: int) -> None:
        with self._conn:
            self._conn.execute("DELETE FROM notes WHERE id = ?", (note_id,))

    def get_notes_for_page(self, book_key: str, page: int) -> list[NoteRecord]:
        return self.get_notes_for_pages(book_key, [page])

    def get_notes_for_pages(self, book_key: str, pages: Iterable[int]) -> list[NoteRecord]:
        page_list = list(pages)
        if not page_list:
            return []
        placeholders = ",".join("?" for _ in page_list)
        rows = self._conn.execute(
            f"SELECT id, path, page, x, y, content FROM notes "
            f"WHERE path = ? AND page IN ({placeholders}) ORDER BY page ASC, id ASC",
            (book_key, *page_list),
        ).fetchall()
        return [self._row_to_note(r) for r in rows]

    def get_all_notes_for_book(self, book_key: str) -> list[NoteRecord]:
        rows = self._conn.execute(
            "SELECT id, path, page, x, y, content FROM notes "
            "WHERE path = ? ORDER BY page ASC, id ASC",
            (book_key,),
        ).fetchall()
        return [self._row_to_note(r) for r in rows]

    @staticmethod
    def _row_to_note(row: sqlite3.Row) -> NoteRecord:
        return NoteRecord(
            note_id=int(row["id"]),
            path=str(row["path"]),
            page=int(row["page"]),
            rel_x=float(row["x"]),
            rel_y=float(row["y"]),
            content=str(row["content"]),
        )

    # -------------------------------------------------------------------------
    # Marca-Texto (Highlights)
    # -------------------------------------------------------------------------
    def add_highlight(
        self,
        book_key: str,
        page: int,
        pdf_rect: tuple[float, float, float, float],
        color: HighlightColor,
        text: str,
    ) -> int:
        x0, y0, x1, y1 = pdf_rect
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._conn:
            cursor = self._conn.execute(
                """
                INSERT INTO highlights
                (book_id, page, x0, y0, x1, y1, color, text, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    book_key,
                    page,
                    min(x0, x1),
                    min(y0, y1),
                    max(x0, x1),
                    max(y0, y1),
                    color.value,
                    text.strip(),
                    now_iso,
                ),
            )
            return int(cursor.lastrowid or 0)

    def delete_highlight(self, highlight_id: int) -> None:
        with self._conn:
            self._conn.execute("DELETE FROM highlights WHERE id = ?", (highlight_id,))

    def get_highlights_for_pages(
        self, book_key: str, pages: Iterable[int]
    ) -> list[HighlightRecord]:
        page_list = list(pages)
        if not page_list:
            return []
        placeholders = ",".join("?" for _ in page_list)
        rows = self._conn.execute(
            f"SELECT id, book_id, page, x0, y0, x1, y1, color, text, created_at "
            f"FROM highlights WHERE book_id = ? AND page IN ({placeholders}) "
            f"ORDER BY page ASC, id ASC",
            (book_key, *page_list),
        ).fetchall()
        return [self._row_to_highlight(r) for r in rows]

    def get_all_highlights_for_book(self, book_key: str) -> list[HighlightRecord]:
        rows = self._conn.execute(
            "SELECT id, book_id, page, x0, y0, x1, y1, color, text, created_at "
            "FROM highlights WHERE book_id = ? ORDER BY page ASC, id ASC",
            (book_key,),
        ).fetchall()
        return [self._row_to_highlight(r) for r in rows]

    @staticmethod
    def _row_to_highlight(row: sqlite3.Row) -> HighlightRecord:
        raw_color = str(row["color"])
        try:
            color = HighlightColor(raw_color)
        except ValueError:
            color = HighlightColor.YELLOW
        return HighlightRecord(
            highlight_id=int(row["id"]),
            book_id=str(row["book_id"]),
            page=int(row["page"]),
            x0=float(row["x0"]),
            y0=float(row["y0"]),
            x1=float(row["x1"]),
            y1=float(row["y1"]),
            color=color,
            text=str(row["text"]),
            created_at=str(row["created_at"]),
        )

    # -------------------------------------------------------------------------
    # Marcadores Rápidos (Bookmarks)
    # -------------------------------------------------------------------------
    def is_bookmarked(self, book_key: str, page: int) -> bool:
        row = self._conn.execute(
            "SELECT 1 FROM bookmarks WHERE book_id = ? AND page = ?",
            (book_key, page),
        ).fetchone()
        return row is not None

    def toggle_bookmark(self, book_key: str, page: int, label: str = "") -> bool:
        if self.is_bookmarked(book_key, page):
            with self._conn:
                self._conn.execute(
                    "DELETE FROM bookmarks WHERE book_id = ? AND page = ?",
                    (book_key, page),
                )
            return False
        now_iso = datetime.now(timezone.utc).isoformat()
        clean_label = label.strip() or f"Página {page + 1}"
        with self._conn:
            self._conn.execute(
                "INSERT INTO bookmarks (book_id, page, label, created_at) VALUES (?, ?, ?, ?)",
                (book_key, page, clean_label, now_iso),
            )
        return True

    def delete_bookmark(self, bookmark_id: int) -> None:
        with self._conn:
            self._conn.execute("DELETE FROM bookmarks WHERE id = ?", (bookmark_id,))

    def get_bookmarks_for_book(self, book_key: str) -> list[BookmarkRecord]:
        rows = self._conn.execute(
            "SELECT id, book_id, page, label, created_at "
            "FROM bookmarks WHERE book_id = ? ORDER BY page ASC, id ASC",
            (book_key,),
        ).fetchall()
        return [
            BookmarkRecord(
                bookmark_id=int(r["id"]),
                book_id=str(r["book_id"]),
                page=int(r["page"]),
                label=str(r["label"]),
                created_at=str(r["created_at"]),
            )
            for r in rows
        ]

    # -------------------------------------------------------------------------
    # Sessões e Estatísticas de Leitura (Reading Analytics)
    # -------------------------------------------------------------------------
    def record_reading_session(
        self,
        book_id: str,
        started_at: str,
        ended_at: str,
        duration_seconds: int,
        pages_read: int,
    ) -> int:
        safe_duration = max(0, int(duration_seconds))
        safe_pages = max(0, int(pages_read))
        with self._conn:
            cursor = self._conn.execute(
                """
                INSERT INTO reading_sessions
                (book_id, started_at, ended_at, duration_seconds, pages_read)
                VALUES (?, ?, ?, ?, ?)
                """,
                (book_id, started_at, ended_at, safe_duration, safe_pages),
            )
            return int(cursor.lastrowid or 0)

    def get_book_stats(self, book_id: str) -> BookStats:
        row = self._conn.execute(
            """
            SELECT COALESCE(SUM(duration_seconds), 0) AS total_sec,
                   COALESCE(SUM(pages_read), 0) AS total_pages_read,
                   COUNT(*) AS sessions_count
            FROM reading_sessions
            WHERE book_id = ?
            """,
            (book_id,),
        ).fetchone()
        prog = self.get_progress_record(book_id)
        return BookStats(
            book_id=book_id,
            total_seconds=int(row["total_sec"]) if row else 0,
            total_pages_read=int(row["total_pages_read"]) if row else 0,
            sessions_count=int(row["sessions_count"]) if row else 0,
            current_page=prog.page if prog else 0,
            total_pages=prog.total_pages if prog else 0,
        )

    def get_global_stats(self) -> GlobalReadingStats:
        sess = self._conn.execute(
            """
            SELECT COALESCE(SUM(duration_seconds), 0) AS total_sec,
                   COALESCE(SUM(pages_read), 0) AS total_pages_read,
                   COUNT(*) AS sessions_count
            FROM reading_sessions
            """
        ).fetchone()
        progress_map = self.get_all_progress_map()
        completed = sum(1 for p in progress_map.values() if p.is_completed)
        in_progress = sum(1 for p in progress_map.values() if p.is_in_progress)
        notes_count = int(self._conn.execute("SELECT COUNT(*) FROM notes").fetchone()[0])
        hl_count = int(self._conn.execute("SELECT COUNT(*) FROM highlights").fetchone()[0])
        bm_count = int(self._conn.execute("SELECT COUNT(*) FROM bookmarks").fetchone()[0])
        return GlobalReadingStats(
            total_seconds=int(sess["total_sec"]) if sess else 0,
            total_pages_read=int(sess["total_pages_read"]) if sess else 0,
            sessions_count=int(sess["sessions_count"]) if sess else 0,
            books_completed=completed,
            books_in_progress=in_progress,
            total_notes=notes_count,
            total_highlights=hl_count,
            total_bookmarks=bm_count,
        )

    # -------------------------------------------------------------------------
    # Snapshot Completo para Backup / Restauração JSON
    # -------------------------------------------------------------------------
    def export_snapshot(self) -> dict[str, Any]:
        tables = (
            "books",
            "progress",
            "settings",
            "favorites",
            "notes",
            "recent_books",
            "book_preferences",
            "highlights",
            "bookmarks",
            "reading_sessions",
        )
        data: dict[str, list[dict[str, Any]]] = {}
        for table in tables:
            rows = self._conn.execute(f"SELECT * FROM {table}").fetchall()
            data[table] = [dict(row) for row in rows]
        return {
            "schema_version": self.get_schema_version(),
            "exported_at": datetime.now(timezone.utc).isoformat(),
            "tables": data,
        }

    def import_snapshot(self, payload: dict[str, Any], replace: bool = False) -> dict[str, int]:
        tables_data = payload.get("tables")
        if not isinstance(tables_data, dict):
            raise ValueError("Arquivo de backup inválido: chave 'tables' ausente.")

        counts: dict[str, int] = {}
        table_specs = (
            ("books", ("book_id", "rel_path", "last_abs_path", "fingerprint", "updated_at"), True),
            ("progress", ("path", "page", "total_pages"), True),
            ("settings", ("key", "value"), True),
            ("favorites", ("path",), True),
            ("recent_books", ("book_id", "last_abs_path", "title", "last_opened_at"), True),
            (
                "book_preferences",
                (
                    "scope_key",
                    "double_page",
                    "oriental_mode",
                    "fit_mode",
                    "color_filter",
                    "continuous_scroll",
                    "epub_font_size",
                ),
                True,
            ),
            ("notes", ("path", "page", "x", "y", "content"), False),
            (
                "highlights",
                ("book_id", "page", "x0", "y0", "x1", "y1", "color", "text", "created_at"),
                False,
            ),
            ("bookmarks", ("book_id", "page", "label", "created_at"), True),
            (
                "reading_sessions",
                ("book_id", "started_at", "ended_at", "duration_seconds", "pages_read"),
                False,
            ),
        )

        with self._conn:
            if replace:
                for table_name, _cols, _is_upsert in table_specs:
                    self._conn.execute(f"DELETE FROM {table_name}")

            for table_name, cols, is_upsert in table_specs:
                rows = tables_data.get(table_name, [])
                if not isinstance(rows, list):
                    continue
                placeholders = ",".join("?" for _ in cols)
                col_list = ",".join(cols)
                verb = "INSERT OR REPLACE" if is_upsert else "INSERT OR IGNORE"
                sql = f"{verb} INTO {table_name} ({col_list}) VALUES ({placeholders})"
                inserted = 0
                for row in rows:
                    if not isinstance(row, dict):
                        continue
                    values = tuple(row.get(c) for c in cols)
                    if all(v is None for v in values):
                        continue
                    self._conn.execute(sql, values)
                    inserted += 1
                counts[table_name] = inserted

        return counts
