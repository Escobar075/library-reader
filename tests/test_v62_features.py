"""Testes unitários da v6.2: Modo Portátil, Leitura em Abas e Estante (ordenar/filtrar)."""

import os
from pathlib import Path

from library_reader.config import (
    PORTABLE_DATA_ENV,
    PORTABLE_FLAG_NAME,
    is_portable_mode,
    resolve_data_dir,
)
from library_reader.domain.models import TreeNodeData
from library_reader.ui.shelf_view import filter_and_sort_books
from library_reader.ui.state import TabSessionManager


def test_portable_mode_via_flag_and_env(tmp_path: Path) -> None:
    old_env = os.environ.pop(PORTABLE_DATA_ENV, None)
    try:
        assert is_portable_mode(tmp_path) is False

        (tmp_path / PORTABLE_FLAG_NAME).write_text("", encoding="utf-8")
        assert is_portable_mode(tmp_path) is True
        resolved = Path(resolve_data_dir(tmp_path))
        assert resolved == tmp_path / "library_reader_data"
        assert resolved.is_dir()

        custom_dir = tmp_path / "sync_drive_dir"
        os.environ[PORTABLE_DATA_ENV] = str(custom_dir)
        assert is_portable_mode(tmp_path) is True
        assert Path(resolve_data_dir(tmp_path)) == custom_dir.resolve()
        assert custom_dir.is_dir()
    finally:
        os.environ.pop(PORTABLE_DATA_ENV, None)
        if old_env is not None:
            os.environ[PORTABLE_DATA_ENV] = old_env


def test_tab_session_manager_lifecycle() -> None:
    mgr = TabSessionManager()
    assert mgr.active_tab is None

    tab1, created1 = mgr.open_or_activate("b1", "/lib/livro1.pdf", page_num=5)
    assert created1 is True
    assert tab1.title == "livro1.pdf"
    assert mgr.active_index == 0

    # Reabrir mesmo livro não duplica aba
    tab1_again, created_again = mgr.open_or_activate("b1", "/lib/livro1.pdf", page_num=0)
    assert created_again is False
    assert tab1_again.page_num == 5
    assert len(mgr.tabs) == 1

    mgr.open_or_activate("b2", "/lib/livro2.epub", page_num=12)
    assert len(mgr.tabs) == 2
    assert mgr.active_index == 1

    mgr.update_active_snapshot(page_num=20, zoom_scale=1.5, nav_back=[12], nav_forward=[])
    assert mgr.active_tab is not None
    assert mgr.active_tab.page_num == 20
    assert mgr.active_tab.zoom_scale == 1.5

    # Alternar abas
    assert mgr.cycle_next() is not None and mgr.active_index == 0
    assert mgr.cycle_prev() is not None and mgr.active_index == 1

    # Fechar aba ativa volta para a restante
    remaining = mgr.close(1)
    assert remaining is not None and remaining.book_id == "b1"
    assert mgr.close(0) is None
    assert mgr.active_index == -1


def test_shelf_filter_and_sort_books() -> None:
    books = [
        TreeNodeData("Zeta.pdf", "/z.pdf", False, is_favorite=False, progress_percent=20),
        TreeNodeData("Alpha.epub", "/a.epub", False, is_favorite=True, progress_percent=80),
        TreeNodeData("Manga.cbz", "/m.cbz", False, is_favorite=False, is_completed=True),
        TreeNodeData("Kindle.mobi", "/k.mobi", False, is_favorite=True, progress_percent=0),
    ]

    by_name = filter_and_sort_books(books, sort_by="A–Z", format_filter="Todos")
    assert [b.name for b in by_name] == ["Alpha.epub", "Kindle.mobi", "Manga.cbz", "Zeta.pdf"]

    by_progress = filter_and_sort_books(books, sort_by="Progresso", format_filter="Todos")
    assert [b.name for b in by_progress] == ["Manga.cbz", "Alpha.epub", "Zeta.pdf", "Kindle.mobi"]

    by_fav = filter_and_sort_books(books, sort_by="Favoritos", format_filter="Todos")
    assert [b.name for b in by_fav[:2]] == ["Alpha.epub", "Kindle.mobi"]

    only_comics = filter_and_sort_books(books, sort_by="A–Z", format_filter="CBZ/CBR")
    assert [b.name for b in only_comics] == ["Manga.cbz"]

    only_pdf = filter_and_sort_books(books, sort_by="A–Z", format_filter="PDF")
    assert [b.name for b in only_pdf] == ["Zeta.pdf"]
