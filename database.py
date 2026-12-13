"""Camada de persistência em SQLite com identificação portável, histórico e preferências."""

import hashlib
import os
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, Iterable, List, Optional

from config import ColorFilter, FINGERPRINT_CHUNK_BYTES, FitMode


def compute_file_fingerprint(file_path: str) -> Optional[str]:
    """Calcula um hash SHA-256 rápido dos primeiros 64 KB do arquivo para identificação portável."""
    if not file_path or not os.path.isfile(file_path):
        return None
    try:
        hasher = hashlib.sha256()
        with open(file_path, "rb") as stream:
            chunk = stream.read(FINGERPRINT_CHUNK_BYTES)
            hasher.update(chunk)
        return hasher.hexdigest()
    except OSError:
        return None


def compute_relative_path(abs_path: str, base_path: str) -> str:
    """Retorna o caminho relativo à pasta da biblioteca quando possível."""
    if base_path:
        try:
            rel = os.path.relpath(abs_path, base_path)
            if not rel.startswith(".."):
                return rel.replace("\\", "/")
        except ValueError:
            pass
    return os.path.basename(abs_path)


@dataclass(frozen=True)
class NoteRecord:
    """Representa uma anotação ancorada a uma página específica (coordenadas 0..1 por página)."""

    note_id: int
    path: str
    page: int
    rel_x: float
    rel_y: float
    content: str


@dataclass(frozen=True)
class ProgressRecord:
    """Representa o progresso de leitura salvo para um livro."""

    book_id: str
    page: int
    total_pages: int

    @property
    def is_completed(self) -> bool:
        return self.total_pages > 0 and self.page >= (self.total_pages - 1)

    @property
    def is_in_progress(self) -> bool:
        return self.total_pages > 0 and 0 < self.page < (self.total_pages - 1)

    @property
    def percent(self) -> int:
        if self.total_pages <= 0:
            return 0
        return min(100, max(0, int(round(((self.page + 1) / self.total_pages) * 100))))


@dataclass(frozen=True)
class RecentBookRecord:
    """Representa um título no histórico recente (Continuar Lendo)."""

    book_id: str
    last_abs_path: str
    title: str
    last_opened_at: str


@dataclass(frozen=True)
class ReadingPreferences:
    """Preferências de leitura memorizadas por livro ou categoria."""

    double_page_mode: bool = False
    oriental_reading_mode: bool = False
    fit_mode: FitMode = FitMode.FIT_PAGE
    color_filter: ColorFilter = ColorFilter.NORMAL
    continuous_scroll_mode: bool = False


class LibraryRepository:
    """Gerencia a persistência de dados do leitor em banco SQLite com chaves portáveis."""

    def __init__(self, db_path: str) -> None:
        self._conn = sqlite3.connect(db_path)
        self._conn.row_factory = sqlite3.Row
        self._initialize_schema()

    def _initialize_schema(self) -> None:
        with self._conn:
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS books (
                    book_id TEXT PRIMARY KEY,
                    rel_path TEXT,
                    last_abs_path TEXT,
                    fingerprint TEXT,
                    updated_at TEXT
                )
                """
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS progress (
                    path TEXT PRIMARY KEY,
                    page INTEGER NOT NULL,
                    total_pages INTEGER NOT NULL DEFAULT 0
                )
                """
            )
            self._conn.execute(
                "CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)"
            )
            self._conn.execute(
                "CREATE TABLE IF NOT EXISTS favorites (path TEXT PRIMARY KEY)"
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS notes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    path TEXT NOT NULL,
                    page INTEGER NOT NULL,
                    x REAL NOT NULL,
                    y REAL NOT NULL,
                    content TEXT NOT NULL
                )
                """
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS recent_books (
                    book_id TEXT PRIMARY KEY,
                    last_abs_path TEXT NOT NULL,
                    title TEXT NOT NULL,
                    last_opened_at TEXT NOT NULL
                )
                """
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS book_preferences (
                    scope_key TEXT PRIMARY KEY,
                    double_page INTEGER NOT NULL DEFAULT 0,
                    oriental_mode INTEGER NOT NULL DEFAULT 0,
                    fit_mode TEXT NOT NULL DEFAULT 'fit_page',
                    color_filter TEXT NOT NULL DEFAULT 'normal',
                    continuous_scroll INTEGER NOT NULL DEFAULT 0
                )
                """
            )
            self._migrate_legacy_tables()

    def _migrate_legacy_tables(self) -> None:
        """Garante compatibilidade automática com bancos criados em versões anteriores."""
        # Migração da tabela notes (sem coluna id)
        notes_cols = {
            row["name"]
            for row in self._conn.execute("PRAGMA table_info(notes)").fetchall()
        }
        if "id" not in notes_cols:
            self._conn.execute("ALTER TABLE notes RENAME TO notes_legacy")
            self._conn.execute(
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
            self._conn.execute(
                "INSERT INTO notes (path, page, x, y, content) "
                "SELECT path, page, x, y, content FROM notes_legacy"
            )
            self._conn.execute("DROP TABLE notes_legacy")

        # Migração da tabela progress (sem coluna total_pages)
        progress_cols = {
            row["name"]
            for row in self._conn.execute("PRAGMA table_info(progress)").fetchall()
        }
        if "total_pages" not in progress_cols:
            self._conn.execute(
                "ALTER TABLE progress ADD COLUMN total_pages INTEGER NOT NULL DEFAULT 0"
            )

    def close(self) -> None:
        """Fecha a conexão com o banco de dados com segurança."""
        self._conn.close()

    # =========================================================================
    # Identificação Portável de Livros (RelPath + Fingerprint 64KB)
    # =========================================================================
    def resolve_book_id(self, abs_path: str, base_path: str = "") -> str:
        """Resolve ou cria uma chave portável para o livro, migrando registros legados se necessário."""
        norm_abs = os.path.abspath(abs_path) if abs_path else ""
        rel_path = compute_relative_path(norm_abs, base_path)
        fingerprint = compute_file_fingerprint(norm_abs)
        now_iso = datetime.now(timezone.utc).isoformat()

        # 1. Busca na tabela books por caminho absoluto, relativo ou fingerprint
        existing = self._conn.execute(
            "SELECT book_id FROM books WHERE last_abs_path = ?", (norm_abs,)
        ).fetchone()
        if existing is None and fingerprint:
            existing = self._conn.execute(
                "SELECT book_id FROM books WHERE fingerprint = ?", (fingerprint,)
            ).fetchone()
        if existing is None and rel_path:
            existing = self._conn.execute(
                "SELECT book_id FROM books WHERE rel_path = ?", (rel_path,)
            ).fetchone()

        if existing is not None:
            book_id = str(existing["book_id"])
            with self._conn:
                self._conn.execute(
                    """
                    UPDATE books
                    SET rel_path = ?, last_abs_path = ?, fingerprint = COALESCE(?, fingerprint), updated_at = ?
                    WHERE book_id = ?
                    """,
                    (rel_path, norm_abs, fingerprint, now_iso, book_id),
                )
                self._conn.execute(
                    "UPDATE recent_books SET last_abs_path = ?, title = ? WHERE book_id = ?",
                    (norm_abs, os.path.basename(norm_abs), book_id),
                )
            return book_id

        # 2. Cria novo book_id portável (preferência para fingerprint)
        book_id = f"fp:{fingerprint}" if fingerprint else f"rel:{rel_path}"

        with self._conn:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO books (book_id, rel_path, last_abs_path, fingerprint, updated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (book_id, rel_path, norm_abs, fingerprint, now_iso),
            )
            # Migra dados legados que usavam o caminho absoluto direto como chave
            self._migrate_legacy_key_references(norm_abs, book_id)

        return book_id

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

    def lookup_book_id_fast(self, abs_path: str, base_path: str = "") -> Optional[str]:
        """Consulta rápida no banco sem reler o arquivo do disco (ideal para varredura da árvore)."""
        norm_abs = os.path.abspath(abs_path) if abs_path else ""
        rel_path = compute_relative_path(norm_abs, base_path)

        row = self._conn.execute(
            "SELECT book_id FROM books WHERE last_abs_path = ? OR rel_path = ? LIMIT 1",
            (norm_abs, rel_path),
        ).fetchone()
        if row is not None:
            return str(row["book_id"])

        # Fallback para bancos legados ainda não reabertos
        legacy = self._conn.execute(
            "SELECT path FROM progress WHERE path = ? "
            "UNION SELECT path FROM favorites WHERE path = ? LIMIT 1",
            (norm_abs, norm_abs),
        ).fetchone()
        return str(legacy["path"]) if legacy else None

    def get_all_progress_map(self) -> Dict[str, ProgressRecord]:
        """Retorna um dicionário {book_id: ProgressRecord} para cruzamento rápido na árvore."""
        rows = self._conn.execute(
            "SELECT path, page, total_pages FROM progress"
        ).fetchall()
        return {
            str(r["path"]): ProgressRecord(
                book_id=str(r["path"]),
                page=int(r["page"]),
                total_pages=int(r["total_pages"]),
            )
            for r in rows
        }

    # =========================================================================
    # Configurações Gerais
    # =========================================================================
    def get_setting(self, key: str) -> Optional[str]:
        row = self._conn.execute(
            "SELECT value FROM settings WHERE key = ?", (key,)
        ).fetchone()
        return str(row["value"]) if row else None

    def set_setting(self, key: str, value: str) -> None:
        with self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                (key, value),
            )

    # =========================================================================
    # Progresso de Leitura
    # =========================================================================
    def get_progress(self, book_key: str) -> int:
        row = self._conn.execute(
            "SELECT page FROM progress WHERE path = ?", (book_key,)
        ).fetchone()
        return int(row["page"]) if row else 0

    def get_progress_record(self, book_key: str) -> Optional[ProgressRecord]:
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

    # =========================================================================
    # Favoritos
    # =========================================================================
    def is_favorite(self, book_key: str) -> bool:
        row = self._conn.execute(
            "SELECT 1 FROM favorites WHERE path = ?", (book_key,)
        ).fetchone()
        return row is not None

    def toggle_favorite(self, book_key: str) -> bool:
        currently_fav = self.is_favorite(book_key)
        with self._conn:
            if currently_fav:
                self._conn.execute("DELETE FROM favorites WHERE path = ?", (book_key,))
                return False
            self._conn.execute("INSERT INTO favorites (path) VALUES (?)", (book_key,))
            return True

    def list_favorite_keys(self) -> List[str]:
        rows = self._conn.execute("SELECT path FROM favorites").fetchall()
        return [str(row["path"]) for row in rows]

    def list_favorite_paths(self) -> List[str]:
        """Retorna os caminhos absolutos mais recentes dos livros favoritados."""
        rows = self._conn.execute(
            """
            SELECT COALESCE(b.last_abs_path, f.path) AS resolved_path
            FROM favorites f
            LEFT JOIN books b ON b.book_id = f.path
            """
        ).fetchall()
        return [str(row["resolved_path"]) for row in rows if row["resolved_path"]]

    # =========================================================================
    # Histórico Recente ("Continuar Lendo")
    # =========================================================================
    def record_recent_book(self, book_id: str, abs_path: str) -> None:
        now_iso = datetime.now(timezone.utc).isoformat()
        title = os.path.basename(abs_path)
        with self._conn:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO recent_books (book_id, last_abs_path, title, last_opened_at)
                VALUES (?, ?, ?, ?)
                """,
                (book_id, os.path.abspath(abs_path), title, now_iso),
            )

    def get_recent_books(self, limit: int = 5) -> List[RecentBookRecord]:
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

    # =========================================================================
    # Preferências Memorizadas por Livro ou Categoria
    # =========================================================================
    def save_preferences(self, scope_key: str, prefs: ReadingPreferences) -> None:
        with self._conn:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO book_preferences
                (scope_key, double_page, oriental_mode, fit_mode, color_filter, continuous_scroll)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    scope_key,
                    int(prefs.double_page_mode),
                    int(prefs.oriental_reading_mode),
                    prefs.fit_mode.value,
                    prefs.color_filter.value,
                    int(prefs.continuous_scroll_mode),
                ),
            )

    def get_preferences(
        self, book_id: str, category: str = ""
    ) -> Optional[ReadingPreferences]:
        """Carrega preferências na ordem de prioridade: livro específico -> categoria."""
        candidate_keys = [f"book:{book_id}"]
        if category and category != "Tudo":
            candidate_keys.append(f"cat:{category.lower()}")

        for key in candidate_keys:
            row = self._conn.execute(
                """
                SELECT double_page, oriental_mode, fit_mode, color_filter, continuous_scroll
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
                )
        return None

    # =========================================================================
    # Anotações
    # =========================================================================
    def add_note(
        self, book_key: str, page: int, rel_x: float, rel_y: float, content: str
    ) -> int:
        with self._conn:
            cursor = self._conn.execute(
                "INSERT INTO notes (path, page, x, y, content) VALUES (?, ?, ?, ?, ?)",
                (book_key, page, rel_x, rel_y, content),
            )
            return int(cursor.lastrowid)

    def update_note(self, note_id: int, content: str) -> None:
        with self._conn:
            self._conn.execute(
                "UPDATE notes SET content = ? WHERE id = ?", (content, note_id)
            )

    def delete_note(self, note_id: int) -> None:
        with self._conn:
            self._conn.execute("DELETE FROM notes WHERE id = ?", (note_id,))

    def get_notes_for_page(self, book_key: str, page: int) -> List[NoteRecord]:
        return self.get_notes_for_pages(book_key, [page])

    def get_notes_for_pages(
        self, book_key: str, pages: Iterable[int]
    ) -> List[NoteRecord]:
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

    def get_all_notes_for_book(self, book_key: str) -> List[NoteRecord]:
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
