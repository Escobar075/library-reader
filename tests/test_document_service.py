"""Testes unitários do DocumentService, filtros de cor e reflow dinâmico de EPUB."""

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import Image

from library_reader.config import MAX_EPUB_FONT_SIZE, MIN_EPUB_FONT_SIZE
from library_reader.domain.enums import ColorFilter, FitMode
from library_reader.services.document_service import DocumentService
from library_reader.services.image_filters import apply_color_filter


@dataclass
class _FakePixmap:
    width: int
    height: int
    samples: bytes


class _FakePage:
    def __init__(self, color: tuple[int, int, int]) -> None:
        self._color = color

    def get_pixmap(self, matrix: Any = None) -> _FakePixmap:
        img = Image.new("RGB", (200, 300), self._color)
        return _FakePixmap(img.width, img.height, img.tobytes())

    def get_textbox(self, rect: Any) -> str:
        return "Texto extraído de teste"

    def search_for(self, term: str) -> list[Any]:
        return []


class _FakeDoc:
    def __init__(self) -> None:
        self._pages = [
            _FakePage((240, 240, 240)),
            _FakePage((200, 220, 240)),
            _FakePage((255, 255, 255)),
        ]
        self.page_count = len(self._pages)
        self.layout_calls: list[int] = []

    def set_layout(self, width: int, height: int, fontsize: int) -> None:
        self.layout_calls.append(fontsize)

    def load_page(self, idx: int) -> _FakePage:
        return self._pages[idx]

    def get_toc(self, simple: bool = True) -> list[list[Any]]:
        return [[1, "Introdução", 1], [1, "Capítulo 2", 2]]

    def close(self) -> None:
        pass


def test_color_filters_transform_pixels() -> None:
    white = Image.new("RGB", (10, 10), (255, 255, 255))
    night = apply_color_filter(white, ColorFilter.NIGHT)
    assert night.getpixel((0, 0)) == (0, 0, 0)

    sepia = apply_color_filter(white, ColorFilter.SEPIA)
    r, g, b = sepia.getpixel((0, 0))
    assert r >= g >= b


def test_compose_single_double_and_continuous_views(tmp_path: Path) -> None:
    dummy_pdf = tmp_path / "sample.pdf"
    dummy_pdf.write_bytes(b"%PDF-1.4")

    service = DocumentService(doc_opener=lambda _p: _FakeDoc())
    service.open_document(str(dummy_pdf))
    assert service.is_reflowable is False
    assert service.set_font_size(18) is False

    single = service.compose_view(0, 800, 600, 1.0, False, False, FitMode.FIT_PAGE)
    assert len(single.slots) == 1
    assert single.slots[0].page_index == 0

    double_oriental = service.compose_view(0, 800, 600, 1.0, True, True, FitMode.FIT_PAGE)
    assert [s.page_index for s in double_oriental.slots] == [1, 0]

    continuous = service.compose_continuous_view(1, 800, 600, 1.0, FitMode.FIT_WIDTH)
    assert [s.page_index for s in continuous.slots] == [0, 1, 2]

    assert service.extract_text_in_rect(0, (0, 0, 10, 10)) == "Texto extraído de teste"
    assert len(service.get_toc()) == 2
    service.shutdown()


def test_epub_dynamic_font_size_reflow(tmp_path: Path) -> None:
    dummy_epub = tmp_path / "livro.epub"
    dummy_epub.write_bytes(b"PK-epub")
    fake_doc = _FakeDoc()

    service = DocumentService(doc_opener=lambda _p: fake_doc)
    service.open_document(str(dummy_epub), font_size=14)
    assert service.is_reflowable is True
    assert service.font_size == 14
    assert fake_doc.layout_calls == [14]

    assert service.set_font_size(18) is True
    assert service.font_size == 18
    assert fake_doc.layout_calls == [14, 18]

    # Clamp nos limites
    assert service.set_font_size(99) is True
    assert service.font_size == MAX_EPUB_FONT_SIZE
    assert service.set_font_size(2) is True
    assert service.font_size == MIN_EPUB_FONT_SIZE
    assert service.set_font_size(MIN_EPUB_FONT_SIZE) is False
    service.shutdown()
