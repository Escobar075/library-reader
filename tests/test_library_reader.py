"""Suíte de testes unitários cobrindo todos os módulos e recursos do Library Reader v4."""

import sqlite3
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import List

from PIL import Image

PROJECT_ROOT = str(Path(__file__).resolve().parent.parent)
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from config import COMMAND_CATEGORIES, ColorFilter, FitMode, LibraryFilter
from database import LibraryRepository, ReadingPreferences
from document_service import DocumentService, TocEntry
from library_scanner import LibraryScanner
from notes_exporter import format_notes_export


# =============================================================================
# Testes do LibraryRepository (Portabilidade, Progresso, Recentes, Preferências)
# =============================================================================
def test_portable_book_identity_survives_folder_move(tmp_path: Path) -> None:
    lib_dir = tmp_path / "Biblioteca"
    pasta_a = lib_dir / "PastaA"
    pasta_b = lib_dir / "PastaB"
    pasta_a.mkdir(parents=True)
    pasta_b.mkdir(parents=True)

    original_file = pasta_a / "clean_code.pdf"
    original_file.write_bytes(b"%PDF-1.4 conteudo unico do livro clean code")

    repo = LibraryRepository(str(tmp_path / "test.db"))
    book_id_1 = repo.resolve_book_id(str(original_file), str(lib_dir))
    repo.save_progress(book_id_1, 15, total_pages=100)
    repo.add_note(book_id_1, 15, 0.3, 0.4, "Nota importante")
    repo.toggle_favorite(book_id_1)

    # Move e renomeia o arquivo para outra pasta
    moved_file = pasta_b / "clean_code_editado.pdf"
    original_file.rename(moved_file)

    book_id_2 = repo.resolve_book_id(str(moved_file), str(lib_dir))
    assert book_id_1 == book_id_2
    assert repo.get_progress(book_id_2) == 15
    assert repo.is_favorite(book_id_2) is True
    assert len(repo.get_all_notes_for_book(book_id_2)) == 1
    repo.close()


def test_recent_books_and_reading_preferences(tmp_path: Path) -> None:
    repo = LibraryRepository(str(tmp_path / "prefs.db"))
    f1 = tmp_path / "manga.cbz"
    f2 = tmp_path / "livro.pdf"
    f1.write_bytes(b"manga-bytes")
    f2.write_bytes(b"livro-bytes")

    id1 = repo.resolve_book_id(str(f1), str(tmp_path))
    id2 = repo.resolve_book_id(str(f2), str(tmp_path))
    repo.record_recent_book(id1, str(f1))
    repo.record_recent_book(id2, str(f2))

    recents = repo.get_recent_books(limit=5)
    assert len(recents) == 2
    assert recents[0].book_id == id2

    # Preferência por categoria e sobrescrita por livro
    cat_prefs = ReadingPreferences(
        double_page_mode=True,
        oriental_reading_mode=True,
        fit_mode=FitMode.FIT_PAGE,
        color_filter=ColorFilter.SEPIA,
    )
    repo.save_preferences("cat:mangas", cat_prefs)
    loaded_from_cat = repo.get_preferences(id1, category="Mangas")
    assert loaded_from_cat == cat_prefs

    book_prefs = ReadingPreferences(
        double_page_mode=False,
        oriental_reading_mode=False,
        fit_mode=FitMode.FIT_WIDTH,
        color_filter=ColorFilter.NIGHT,
        continuous_scroll_mode=True,
    )
    repo.save_preferences(f"book:{id1}", book_prefs)
    loaded_from_book = repo.get_preferences(id1, category="Mangas")
    assert loaded_from_book == book_prefs
    repo.close()


def test_repository_migrates_legacy_tables(tmp_path: Path) -> None:
    db_file = str(tmp_path / "legacy.db")
    conn = sqlite3.connect(db_file)
    conn.execute("CREATE TABLE progress (path TEXT PRIMARY KEY, page INTEGER)")
    conn.execute("INSERT INTO progress VALUES ('/old.pdf', 7)")
    conn.execute("CREATE TABLE notes (path TEXT, page INTEGER, x REAL, y REAL, content TEXT)")
    conn.execute("INSERT INTO notes VALUES ('/old.pdf', 3, 0.5, 0.5, 'Nota antiga')")
    conn.commit()
    conn.close()

    repo = LibraryRepository(db_file)
    assert repo.get_progress("/old.pdf") == 7
    notes = repo.get_all_notes_for_book("/old.pdf")
    assert len(notes) == 1
    assert notes[0].note_id == 1
    repo.close()


# =============================================================================
# Testes do LibraryScanner (Badges de Progresso e Filtros de Status)
# =============================================================================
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
    prog_map = repo.get_all_progress_map()
    fav_keys = set(repo.list_favorite_keys())
    resolver = lambda p: repo.lookup_book_id_fast(p, str(tmp_path))

    nodes_all, total_all = scanner.scan_directory(
        str(tmp_path),
        favorite_keys=fav_keys,
        progress_map=prog_map,
        key_resolver=resolver,
        library_filter=LibraryFilter.ALL,
    )
    assert total_all == 3
    labels = {c.name: c.display_label for c in nodes_all[0].children}
    assert labels["concluido.pdf"] == "✓ concluido.pdf"
    assert labels["andamento.pdf"] == "★ [50%] andamento.pdf"
    assert labels["novo.pdf"] == "novo.pdf"

    _, total_in_prog = scanner.scan_directory(
        str(tmp_path),
        favorite_keys=fav_keys,
        progress_map=prog_map,
        key_resolver=resolver,
        library_filter=LibraryFilter.IN_PROGRESS,
    )
    assert total_in_prog == 1

    _, total_done = scanner.scan_directory(
        str(tmp_path),
        favorite_keys=fav_keys,
        progress_map=prog_map,
        key_resolver=resolver,
        library_filter=LibraryFilter.COMPLETED,
    )
    assert total_done == 1
    repo.close()


# =============================================================================
# Testes do DocumentService (Filtros, Modo Contínuo, Progressive, Textbox)
# =============================================================================
@dataclass
class _FakeRect:
    x0: float
    y0: float
    x1: float
    y1: float


class _FakePixmap:
    def __init__(self, width: int, height: int, color: tuple[int, int, int]) -> None:
        self.width = width
        self.height = height
        self.samples = Image.new("RGB", (width, height), color).tobytes()


class _FakePage:
    def __init__(self, width: int, height: int, text: str) -> None:
        self._width = width
        self._height = height
        self._text = text

    def get_pixmap(self, matrix=None) -> _FakePixmap:
        return _FakePixmap(self._width, self._height, (240, 240, 240))

    def search_for(self, term: str) -> List[_FakeRect]:
        if term.lower() in self._text.lower():
            return [_FakeRect(10.0, 20.0, 50.0, 35.0)]
        return []

    def get_textbox(self, rect) -> str:
        return self._text


class _FakeDocument:
    def __init__(self) -> None:
        self._pages = [
            _FakePage(400, 600, "Introducao ao Clean Code"),
            _FakePage(400, 600, "Capitulo 1: Nomes Significativos"),
            _FakePage(400, 600, "Capitulo 2: Funcoes e Clean Code"),
        ]
        self.page_count = len(self._pages)

    def load_page(self, idx: int) -> _FakePage:
        return self._pages[idx]

    def get_toc(self, simple: bool = True):
        return [[1, "Introducao", 1], [1, "Capitulo 1", 2], [2, "Secao 2.1", 3]]

    def close(self) -> None:
        pass


def test_document_service_filters_continuous_progressive_and_textbox(tmp_path: Path) -> None:
    dummy_pdf = tmp_path / "sample.pdf"
    dummy_pdf.write_bytes(b"%PDF-1.4")

    service = DocumentService(doc_opener=lambda _p: _FakeDocument())
    service.open_document(str(dummy_pdf))

    # Filtro Noturno (240 -> 15)
    m_night = service.compose_view(
        page_index=0,
        canvas_width=800,
        canvas_height=600,
        zoom_scale=1.0,
        double_page=False,
        oriental_mode=False,
        fit_mode=FitMode.FIT_PAGE,
        color_filter=ColorFilter.NIGHT,
        fast_resample=True,
    )
    assert m_night.image.getpixel((10, 10)) == (15, 15, 15)

    # Filtro Sépia (R >= G >= B)
    m_sepia = service.compose_view(
        page_index=0,
        canvas_width=800,
        canvas_height=600,
        zoom_scale=1.0,
        double_page=False,
        oriental_mode=False,
        fit_mode=FitMode.FIT_PAGE,
        color_filter=ColorFilter.SEPIA,
        fast_resample=False,
    )
    r, g, b = m_sepia.image.getpixel((10, 10))
    assert r >= g >= b

    # Modo Contínuo empilhando páginas 0, 1 e 2
    m_cont = service.compose_continuous_view(
        center_page=1,
        canvas_width=800,
        canvas_height=600,
        zoom_scale=1.0,
        fit_mode=FitMode.FIT_WIDTH,
    )
    assert [s.page_index for s in m_cont.slots] == [0, 1, 2]
    assert m_cont.slots[0].y_start == 0
    assert m_cont.slots[1].y_start > m_cont.slots[0].height
    assert m_cont.slots[2].y_start > m_cont.slots[1].y_start

    # Extração de texto por retângulo
    extracted = service.extract_text_in_rect(1, (0.0, 0.0, 200.0, 100.0))
    assert "Nomes Significativos" in extracted

    service.shutdown()


# =============================================================================
# Testes do Exportador de Notas por Capítulo e Catálogo de Comandos
# =============================================================================
def test_notes_exporter_groups_by_chapter(tmp_path: Path) -> None:
    toc = [
        TocEntry(level=1, title="Capítulo 1: Fundamentos", page=0),
        TocEntry(level=1, title="Capítulo 2: Arquitetura", page=10),
    ]
    repo = LibraryRepository(str(tmp_path / "exp.db"))
    repo.add_note("b1", 2, 0.1, 0.2, "Anotação sobre nomes claros")
    repo.add_note("b1", 14, 0.4, 0.5, "Anotação sobre SOLID")
    notes = repo.get_all_notes_for_book("b1")
    repo.close()

    md = format_notes_export("Clean Code", notes, toc, fmt="md")
    assert "# Notas de Leitura — Clean Code" in md
    assert "## Capítulo 1: Fundamentos" in md
    assert "- **Página 3:** Anotação sobre nomes claros" in md
    assert "## Capítulo 2: Arquitetura" in md
    assert "- **Página 15:** Anotação sobre SOLID" in md

    txt = format_notes_export("Clean Code", notes, toc, fmt="txt")
    assert "[Capítulo 1: Fundamentos]" in txt
    assert "- Página 15: Anotação sobre SOLID" in txt


def test_command_categories_catalog_is_complete(tmp_path: Path) -> None:
    assert len(COMMAND_CATEGORIES) >= 4
    total_commands = sum(len(cat.items) for cat in COMMAND_CATEGORIES)
    assert total_commands >= 20
