"""Testes unitários do LibraryRepository (migração v3, highlights, bookmarks e portabilidade)."""

import sqlite3
from pathlib import Path

from library_reader.domain.enums import ColorFilter, FitMode, HighlightColor
from library_reader.domain.models import ReadingPreferences
from library_reader.infrastructure.migrations import CURRENT_SCHEMA_VERSION
from library_reader.infrastructure.repository import LibraryRepository


def test_portable_book_identity_survives_folder_move(tmp_path: Path) -> None:
    lib_dir = tmp_path / "Biblioteca"
    pasta_a = lib_dir / "PastaA"
    pasta_b = lib_dir / "PastaB"
    pasta_a.mkdir(parents=True)
    pasta_b.mkdir(parents=True)

    original = pasta_a / "clean_code.pdf"
    original.write_bytes(b"%PDF-1.4 conteudo unico do livro clean code")

    repo = LibraryRepository(str(tmp_path / "test.db"))
    assert repo.get_schema_version() == CURRENT_SCHEMA_VERSION

    book_id_1 = repo.resolve_book_id(str(original), str(lib_dir))
    repo.save_progress(book_id_1, 15, total_pages=100)
    repo.add_note(book_id_1, 15, 0.3, 0.4, "Nota importante")
    repo.toggle_favorite(book_id_1)

    moved = pasta_b / "clean_code_editado.pdf"
    original.rename(moved)

    book_id_2 = repo.resolve_book_id(str(moved), str(lib_dir))
    assert book_id_1 == book_id_2
    assert repo.get_progress(book_id_2) == 15
    assert repo.is_favorite(book_id_2) is True
    assert len(repo.get_all_notes_for_book(book_id_2)) == 1
    assert str(moved.resolve()) in repo.get_known_book_lookup_map()
    repo.close()


def test_highlights_and_bookmarks_crud(tmp_path: Path) -> None:
    repo = LibraryRepository(str(tmp_path / "hl_bm.db"))
    book_id = "fp:abc123"

    hl_id = repo.add_highlight(
        book_id, 4, (50.0, 100.0, 200.0, 120.0), HighlightColor.BLUE, "Trecho chave"
    )
    page_hls = repo.get_highlights_for_pages(book_id, [4])
    assert len(page_hls) == 1
    assert page_hls[0].highlight_id == hl_id
    assert page_hls[0].color == HighlightColor.BLUE
    assert page_hls[0].text == "Trecho chave"

    repo.delete_highlight(hl_id)
    assert repo.get_all_highlights_for_book(book_id) == []

    assert repo.is_bookmarked(book_id, 10) is False
    assert repo.toggle_bookmark(book_id, 10, label="Capítulo 3") is True
    assert repo.is_bookmarked(book_id, 10) is True
    bms = repo.get_bookmarks_for_book(book_id)
    assert len(bms) == 1 and bms[0].label == "Capítulo 3"

    assert repo.toggle_bookmark(book_id, 10) is False
    assert repo.is_bookmarked(book_id, 10) is False
    repo.close()


def test_recent_books_and_reading_preferences_with_epub_font(tmp_path: Path) -> None:
    repo = LibraryRepository(str(tmp_path / "prefs.db"))
    f1 = tmp_path / "livro.epub"
    f2 = tmp_path / "hq.cbz"
    f1.write_bytes(b"epub-bytes")
    f2.write_bytes(b"cbz-bytes")

    id1 = repo.resolve_book_id(str(f1), str(tmp_path))
    id2 = repo.resolve_book_id(str(f2), str(tmp_path))
    repo.record_recent_book(id1, str(f1))
    repo.record_recent_book(id2, str(f2))

    recents = repo.get_recent_books(limit=5)
    assert len(recents) == 2
    assert recents[0].book_id == id2

    cat_prefs = ReadingPreferences(
        double_page_mode=True,
        oriental_reading_mode=True,
        fit_mode=FitMode.FIT_PAGE,
        color_filter=ColorFilter.SEPIA,
        epub_font_size=16,
    )
    repo.save_preferences("cat:ebooks", cat_prefs)
    assert repo.get_preferences(id1, category="Ebooks") == cat_prefs

    book_prefs = ReadingPreferences(
        double_page_mode=False,
        oriental_reading_mode=False,
        fit_mode=FitMode.FIT_WIDTH,
        color_filter=ColorFilter.NIGHT,
        continuous_scroll_mode=True,
        epub_font_size=20,
    )
    repo.save_preferences(f"book:{id1}", book_prefs)
    assert repo.get_preferences(id1, category="Ebooks") == book_prefs
    repo.close()


def test_repository_migrates_legacy_tables_to_current_version(tmp_path: Path) -> None:
    db_file = str(tmp_path / "legacy.db")
    conn = sqlite3.connect(db_file)
    conn.execute("CREATE TABLE progress (path TEXT PRIMARY KEY, page INTEGER)")
    conn.execute("INSERT INTO progress VALUES ('/old.pdf', 7)")
    conn.execute("CREATE TABLE notes (path TEXT, page INTEGER, x REAL, y REAL, content TEXT)")
    conn.execute("INSERT INTO notes VALUES ('/old.pdf', 3, 0.5, 0.5, 'Nota antiga')")
    conn.execute(
        """
        CREATE TABLE book_preferences (
            scope_key TEXT PRIMARY KEY,
            double_page INTEGER NOT NULL DEFAULT 0,
            oriental_mode INTEGER NOT NULL DEFAULT 0,
            fit_mode TEXT NOT NULL DEFAULT 'fit_page',
            color_filter TEXT NOT NULL DEFAULT 'normal',
            continuous_scroll INTEGER NOT NULL DEFAULT 0
        )
        """
    )
    conn.execute("INSERT INTO book_preferences (scope_key) VALUES ('book:/old.pdf')")
    conn.commit()
    conn.close()

    repo = LibraryRepository(db_file)
    assert repo.get_schema_version() == CURRENT_SCHEMA_VERSION
    assert repo.get_progress("/old.pdf") == 7
    assert repo.get_all_highlights_for_book("/old.pdf") == []
    assert repo.get_bookmarks_for_book("/old.pdf") == []
    repo.close()
