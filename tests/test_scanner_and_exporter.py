"""Testes unitários do LibraryScanner e do exportador Obsidian (notas + marca-textos)."""

from pathlib import Path

from library_reader.domain.enums import HighlightColor, LibraryFilter
from library_reader.domain.models import HighlightRecord, NoteRecord, TocEntry
from library_reader.infrastructure.repository import LibraryRepository
from library_reader.services.library_scanner import LibraryScanner
from library_reader.services.notes_exporter import format_notes_export


def test_scanner_progress_badges_and_status_filters(tmp_path: Path) -> None:
    (tmp_path / "Livros").mkdir()
    b_done = tmp_path / "Livros" / "concluido.pdf"
    b_mid = tmp_path / "Livros" / "andamento.pdf"
    b_new = tmp_path / "Livros" / "novo.pdf"
    b_done.write_bytes(b"done-1")
    b_mid.write_bytes(b"mid-2")
    b_new.write_bytes(b"new-3")

    repo = LibraryRepository(str(tmp_path / "scan.db"))
    id_done = repo.resolve_book_id(str(b_done), str(tmp_path))
    id_mid = repo.resolve_book_id(str(b_mid), str(tmp_path))
    repo.save_progress(id_done, 9, total_pages=10)
    repo.save_progress(id_mid, 4, total_pages=10)
    repo.toggle_favorite(id_mid)

    scanner = LibraryScanner()
    lookup = repo.get_known_book_lookup_map()
    progress_map = repo.get_all_progress_map()
    fav_keys = set(repo.list_favorite_keys())

    nodes_all, total = scanner.scan_directory(
        str(tmp_path),
        favorite_keys=fav_keys,
        progress_map=progress_map,
        key_resolver=lambda p: lookup.get(str(Path(p).resolve()), p),
        library_filter=LibraryFilter.ALL,
    )
    assert total == 3
    labels = {child.name: child.display_label for child in nodes_all[0].children}
    assert "✓" in labels["concluido.pdf"]
    assert "★" in labels["andamento.pdf"] and "[50%]" in labels["andamento.pdf"]

    _, total_completed = scanner.scan_directory(
        str(tmp_path),
        favorite_keys=fav_keys,
        progress_map=progress_map,
        key_resolver=lambda p: lookup.get(str(Path(p).resolve()), p),
        library_filter=LibraryFilter.COMPLETED,
    )
    assert total_completed == 1
    repo.close()


def test_notes_and_highlights_export_obsidian_and_txt() -> None:
    toc = [
        TocEntry(level=1, title="Capítulo 1: Fundamentos", page=0),
        TocEntry(level=1, title="Capítulo 2: Funções", page=10),
    ]
    notes = [
        NoteRecord(1, "book", 2, 0.1, 0.2, "Nomes significativos."),
        NoteRecord(2, "book", 12, 0.5, 0.5, "Funções pequenas."),
    ]
    highlights = [
        HighlightRecord(
            1,
            "book",
            1,
            10,
            20,
            100,
            40,
            HighlightColor.YELLOW,
            "Código limpo lê-se bem.",
            "2026-12-26",
        )
    ]

    md = format_notes_export(
        "Clean Code", notes, toc, fmt="md", highlights=highlights, progress_percent=42
    )
    assert 'title: "Clean Code"' in md
    assert "progress: 42%" in md
    assert "highlights_count: 1" in md
    assert "> [!quote] Página 2 — Destaque (Amarelo)" in md
    assert "> Código limpo lê-se bem." in md
    assert "## Capítulo 2: Funções" in md
    assert "- **Página 13:** Funções pequenas." in md

    txt = format_notes_export("Clean Code", notes, toc, fmt="txt", highlights=highlights)
    assert "[Capítulo 1: Fundamentos]" in txt
    assert '[Destaque Amarelo] Página 2: "Código limpo lê-se bem."' in txt
    assert "- Página 13: Funções pequenas." in txt
