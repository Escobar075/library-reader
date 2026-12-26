"""Testes unitários do Bloco 3: Reading Analytics (v4), ThumbnailService e Backup JSON."""

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import Image

from library_reader.domain.enums import HighlightColor
from library_reader.infrastructure.migrations import CURRENT_SCHEMA_VERSION
from library_reader.infrastructure.repository import LibraryRepository
from library_reader.services.backup_service import (
    export_backup_file,
    import_backup_file,
)
from library_reader.services.thumbnail_service import ThumbnailService
from library_reader.ui.state import ReaderState
from library_reader.ui.stats_dialog import format_duration


@dataclass
class _FakePix:
    width: int
    height: int
    samples: bytes


class _FakeCoverPage:
    def get_pixmap(self, matrix: Any = None) -> _FakePix:
        img = Image.new("RGB", (300, 450), (120, 40, 200))
        return _FakePix(img.width, img.height, img.tobytes())


class _FakeCoverDoc:
    page_count = 1

    def load_page(self, idx: int) -> _FakeCoverPage:
        return _FakeCoverPage()

    def close(self) -> None:
        pass


def test_reading_sessions_and_stats_calculations(tmp_path: Path) -> None:
    repo = LibraryRepository(str(tmp_path / "stats.db"))
    assert repo.get_schema_version() == CURRENT_SCHEMA_VERSION

    book_id = "fp:book-stats-1"
    repo.save_progress(book_id, 49, total_pages=100)  # restam 50 páginas
    repo.record_reading_session(book_id, "2026-12-26T10:00:00Z", "2026-12-26T10:30:00Z", 1800, 25)
    repo.record_reading_session(book_id, "2026-12-26T11:00:00Z", "2026-12-26T11:30:00Z", 1800, 25)

    stats = repo.get_book_stats(book_id)
    assert stats.total_seconds == 3600
    assert stats.total_pages_read == 50
    assert stats.sessions_count == 2
    assert round(stats.pages_per_hour, 1) == 50.0
    assert stats.estimated_remaining_seconds == 3600

    global_stats = repo.get_global_stats()
    assert global_stats.total_seconds == 3600
    assert global_stats.books_in_progress == 1
    assert format_duration(3660) == "1h 01m"
    assert format_duration(45) == "45s"
    repo.close()


def test_backup_json_export_and_restore_roundtrip(tmp_path: Path) -> None:
    src_repo = LibraryRepository(str(tmp_path / "source.db"))
    book_file = tmp_path / "livro_teste.pdf"
    book_file.write_bytes(b"%PDF-1.4 backup test")
    book_id = src_repo.resolve_book_id(str(book_file), str(tmp_path))

    src_repo.save_progress(book_id, 22, total_pages=120)
    src_repo.toggle_favorite(book_id)
    src_repo.add_note(book_id, 22, 0.2, 0.3, "Nota de backup")
    src_repo.add_highlight(book_id, 22, (10, 10, 90, 30), HighlightColor.GREEN, "Trecho verde")
    src_repo.toggle_bookmark(book_id, 22, label="Cap. 2")
    src_repo.record_reading_session(
        book_id, "2026-12-26T09:00:00Z", "2026-12-26T09:20:00Z", 1200, 15
    )

    backup_json = tmp_path / "backup.json"
    snapshot = export_backup_file(src_repo, str(backup_json))
    assert snapshot["schema_version"] == CURRENT_SCHEMA_VERSION
    src_repo.close()

    dst_repo = LibraryRepository(str(tmp_path / "restored.db"))
    counts = import_backup_file(dst_repo, str(backup_json), replace=True)
    assert counts["progress"] == 1
    assert counts["notes"] == 1
    assert counts["highlights"] == 1
    assert counts["bookmarks"] == 1
    assert counts["reading_sessions"] == 1

    assert dst_repo.get_progress(book_id) == 22
    assert dst_repo.is_favorite(book_id) is True
    assert dst_repo.is_bookmarked(book_id, 22) is True
    assert len(dst_repo.get_all_notes_for_book(book_id)) == 1
    assert len(dst_repo.get_all_highlights_for_book(book_id)) == 1
    assert dst_repo.get_book_stats(book_id).total_seconds == 1200
    dst_repo.close()


def test_thumbnail_service_generates_caches_and_falls_back(tmp_path: Path) -> None:
    cache_dir = tmp_path / "thumbs"
    pdf_file = tmp_path / "capa.pdf"
    pdf_file.write_bytes(b"%PDF-1.4")

    svc = ThumbnailService(
        cache_dir=str(cache_dir),
        size=(100, 150),
        doc_opener=lambda _p: _FakeCoverDoc(),
    )
    img1 = svc.get_thumbnail(str(pdf_file))
    assert img1.size == (100, 150)
    # Verifica se gravou arquivo .jpg no cache
    cached_files = list(cache_dir.glob("*.jpg"))
    assert len(cached_files) == 1

    # Fallback placeholder para arquivo inexistente
    placeholder = svc.get_thumbnail(str(tmp_path / "inexistente.mobi"))
    assert placeholder.size == (100, 150)


def test_reader_state_session_tracking() -> None:
    state = ReaderState()
    state.start_reading_session()
    state.register_pages_turned(3)
    finished = state.finish_reading_session()
    assert finished is not None
    _start, _end, duration, pages = finished
    assert duration >= 0
    assert pages == 3
    assert state.finish_reading_session() is None
