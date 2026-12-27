"""Testes de integração ponta a ponta usando um PDF real gerado via PyMuPDF."""

from pathlib import Path

import pytest

pymupdf = pytest.importorskip("pymupdf")

from library_reader.domain.enums import ColorFilter, FitMode  # noqa: E402
from library_reader.services.document_service import DocumentService  # noqa: E402
from library_reader.services.thumbnail_service import ThumbnailService  # noqa: E402


def _create_real_pdf(path: Path) -> Path:
    doc = pymupdf.open()
    pages_text = [
        "Capitulo 1: Arquitetura Limpa\nIntroducao ao leitor de livros.",
        "Capitulo 2: Busca e Extracao\nPalavraChaveIntegracao para validacao real.",
        "Capitulo 3: Encerramento\nUltima pagina do documento de teste.",
    ]
    for content in pages_text:
        page = doc.new_page(width=595, height=842)
        page.insert_text((72, 100), content, fontsize=14)

    doc.set_toc(
        [
            [1, "Capitulo 1", 1],
            [1, "Capitulo 2", 2],
            [1, "Capitulo 3", 3],
        ]
    )
    doc.save(str(path))
    doc.close()
    return path


def test_real_pdf_toc_search_extract_and_render(tmp_path: Path) -> None:
    pdf_path = _create_real_pdf(tmp_path / "real_sample.pdf")
    service = DocumentService()
    try:
        service.open_document(str(pdf_path))
        assert service.is_open is True
        assert service.page_count == 3

        toc = service.get_toc()
        assert [(e.title, e.page) for e in toc] == [
            ("Capitulo 1", 0),
            ("Capitulo 2", 1),
            ("Capitulo 3", 2),
        ]

        matched_pages = service.search_all_pages("PalavraChaveIntegracao")
        assert matched_pages == [1]

        rects = service.search_rects_on_page(1, "PalavraChaveIntegracao")
        assert len(rects) == 1
        x0, y0, x1, y1 = rects[0]
        extracted = service.extract_text_in_rect(1, (x0 - 4, y0 - 4, x1 + 4, y1 + 4))
        assert "PalavraChaveIntegracao" in extracted

        view = service.compose_view(
            page_index=0,
            canvas_width=800,
            canvas_height=600,
            zoom_scale=1.0,
            double_page=False,
            oriental_mode=False,
            fit_mode=FitMode.FIT_PAGE,
            color_filter=ColorFilter.SEPIA,
        )
        assert view.image.mode == "RGB"
        assert len(view.slots) == 1
    finally:
        service.shutdown()


def test_real_pdf_thumbnail_generation_and_cache(tmp_path: Path) -> None:
    pdf_path = _create_real_pdf(tmp_path / "real_cover.pdf")
    cache_dir = tmp_path / "thumb_cache"

    thumb_svc = ThumbnailService(cache_dir=str(cache_dir), size=(140, 200))
    cover = thumb_svc.get_thumbnail(str(pdf_path))
    assert cover.size == (140, 200)
    assert cover.mode == "RGB"
    assert len(list(cache_dir.glob("*.jpg"))) == 1
