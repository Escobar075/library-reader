"""Serviço thread-safe de renderização, reflow EPUB/MOBI, cache LRU, modo contínuo e busca."""

import logging
import os
import shutil
import tempfile
import threading
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from PIL import Image

from library_reader.config import (
    CONTINUOUS_PAGE_GAP_PX,
    DEFAULT_EPUB_FONT_SIZE,
    MAX_EPUB_FONT_SIZE,
    MAX_PAGE_CACHE_SIZE,
    MIN_EPUB_FONT_SIZE,
    REFLOWABLE_EXTENSIONS,
    RENDER_DPI_SCALE,
)
from library_reader.domain.enums import ColorFilter, FitMode
from library_reader.domain.models import PageSlot, RenderMetrics, TocEntry
from library_reader.services.image_filters import (
    apply_color_filter,
    compute_fit_ratio,
    merge_double_page_spread,
)

logger = logging.getLogger(__name__)

try:
    import pymupdf
except ImportError:  # pragma: no cover
    pymupdf = None  # type: ignore[assignment]

try:
    import mobi
except ImportError:  # pragma: no cover
    mobi = None  # type: ignore[assignment]


class DocumentService:
    """Encapsula PyMuPDF, conversão de MOBI, reflow tipográfico, cache LRU e extração."""

    def __init__(self, doc_opener: Any | None = None) -> None:
        self._doc: Any | None = None
        self._doc_opener = doc_opener
        self._file_path: str = ""
        self._temp_dir: str | None = None
        self._font_size: int = DEFAULT_EPUB_FONT_SIZE
        self._page_cache: OrderedDict[tuple[int, ColorFilter], Image.Image] = OrderedDict()
        self._lock = threading.RLock()
        self._doc_version: int = 0
        self._prefetch_executor = ThreadPoolExecutor(
            max_workers=1, thread_name_prefix="page-prefetch"
        )

    @property
    def is_open(self) -> bool:
        with self._lock:
            return self._doc is not None

    @property
    def file_path(self) -> str:
        with self._lock:
            return self._file_path

    @property
    def page_count(self) -> int:
        with self._lock:
            return int(self._doc.page_count) if self._doc is not None else 0

    @property
    def is_reflowable(self) -> bool:
        with self._lock:
            return bool(
                self._doc is not None and self._file_path.lower().endswith(REFLOWABLE_EXTENSIONS)
            )

    @property
    def font_size(self) -> int:
        with self._lock:
            return self._font_size

    def open_document(self, path: str, font_size: int = DEFAULT_EPUB_FONT_SIZE) -> None:
        """Abre um documento suportado e aplica layout inicial se for reflowable."""
        if not path or not os.path.exists(path):
            raise FileNotFoundError(f"Arquivo não encontrado: {path}")

        opener = self._doc_opener or (pymupdf.open if pymupdf is not None else None)
        if opener is None:
            raise RuntimeError("PyMuPDF (pymupdf) não está instalado.")

        clamped_font = max(MIN_EPUB_FONT_SIZE, min(int(font_size), MAX_EPUB_FONT_SIZE))
        with self._lock:
            self.close()
            self._file_path = path
            self._font_size = clamped_font
            self._doc_version += 1

            if path.lower().endswith(".mobi"):
                self._doc = self._open_mobi(path, opener)
            else:
                self._doc = opener(path)

            if path.lower().endswith(REFLOWABLE_EXTENSIONS):
                self._apply_reflow_layout(clamped_font)

    def _open_mobi(self, path: str, opener: Any) -> Any:
        if mobi is None:
            raise RuntimeError("Biblioteca 'mobi' não está instalada.")
        self._temp_dir = tempfile.mkdtemp(prefix="library_reader_")
        _, extracted_path = mobi.extract(path)
        target_html = os.path.join(self._temp_dir, "content.html")
        shutil.move(extracted_path, target_html)
        return opener(target_html)

    def _apply_reflow_layout(self, font_size: int) -> None:
        if self._doc is not None and hasattr(self._doc, "set_layout"):
            try:
                self._doc.set_layout(width=600, height=800, fontsize=font_size)
            except RuntimeError:
                logger.debug("set_layout não suportado para %s", self._file_path)

    def set_font_size(self, new_size: int) -> bool:
        """Ajusta dinamicamente o tamanho de fonte em documentos reflowable (EPUB/MOBI)."""
        clamped = max(MIN_EPUB_FONT_SIZE, min(int(new_size), MAX_EPUB_FONT_SIZE))
        with self._lock:
            if not self.is_reflowable:
                return False
            if clamped == self._font_size:
                return False
            self._font_size = clamped
            self._apply_reflow_layout(clamped)
            self._page_cache.clear()
            self._doc_version += 1
            return True

    def close(self) -> None:
        """Libera documento aberto, cache de páginas e arquivos temporários."""
        with self._lock:
            self._doc_version += 1
            if self._doc is not None:
                self._doc.close()
                self._doc = None

            self._page_cache.clear()
            self._file_path = ""
            self._font_size = DEFAULT_EPUB_FONT_SIZE

            if self._temp_dir and os.path.exists(self._temp_dir):
                shutil.rmtree(self._temp_dir, ignore_errors=True)
                self._temp_dir = None

    def shutdown(self) -> None:
        """Encerra recursos e pool de threads ao fechar a aplicação."""
        self.close()
        self._prefetch_executor.shutdown(wait=False, cancel_futures=True)

    @staticmethod
    def apply_color_filter(image: Image.Image, color_filter: ColorFilter) -> Image.Image:
        return apply_color_filter(image, color_filter)

    def _render_single_page_raw(
        self, page_index: int, color_filter: ColorFilter = ColorFilter.NORMAL
    ) -> Image.Image:
        """Renderiza uma página individual em alta resolução com filtro e cache LRU."""
        cache_key = (page_index, color_filter)
        with self._lock:
            if self._doc is None:
                raise RuntimeError("Nenhum documento aberto para renderização.")

            if cache_key in self._page_cache:
                self._page_cache.move_to_end(cache_key)
                return self._page_cache[cache_key]

            page = self._doc.load_page(page_index)
            matrix = (
                pymupdf.Matrix(RENDER_DPI_SCALE, RENDER_DPI_SCALE)
                if pymupdf is not None
                else (RENDER_DPI_SCALE, RENDER_DPI_SCALE)
            )
            pixmap = page.get_pixmap(matrix=matrix)
            image = Image.frombytes("RGB", (int(pixmap.width), int(pixmap.height)), pixmap.samples)
            filtered = apply_color_filter(image, color_filter)

            self._page_cache[cache_key] = filtered
            if len(self._page_cache) > MAX_PAGE_CACHE_SIZE:
                self._page_cache.popitem(last=False)

            return filtered

    def prefetch_neighbors(
        self,
        page_index: int,
        double_page: bool,
        color_filter: ColorFilter = ColorFilter.NORMAL,
    ) -> None:
        """Agenda o pré-carregamento silencioso das páginas adjacentes em segundo plano."""
        with self._lock:
            if self._doc is None:
                return
            total = int(self._doc.page_count)
            version = self._doc_version

        step = 2 if double_page else 1
        candidates = [page_index + step, page_index - step]
        if double_page:
            candidates.extend([page_index + step + 1, page_index - step + 1])

        valid_pages = [p for p in candidates if 0 <= p < total]
        if valid_pages:
            self._prefetch_executor.submit(
                self._prefetch_worker, version, valid_pages, color_filter
            )

    def _prefetch_worker(
        self,
        expected_version: int,
        page_indices: list[int],
        color_filter: ColorFilter,
    ) -> None:
        for idx in page_indices:
            with self._lock:
                if self._doc is None or self._doc_version != expected_version:
                    return
                if (idx, color_filter) in self._page_cache:
                    continue
            try:
                self._render_single_page_raw(idx, color_filter)
            except Exception:
                logger.debug("Prefetch interrompido na página %s", idx, exc_info=True)
                return

    @staticmethod
    def _resampling_mode(fast_resample: bool) -> Image.Resampling:
        return Image.Resampling.BILINEAR if fast_resample else Image.Resampling.LANCZOS

    def compose_view(
        self,
        page_index: int,
        canvas_width: int,
        canvas_height: int,
        zoom_scale: float,
        double_page: bool,
        oriental_mode: bool,
        fit_mode: FitMode = FitMode.FIT_PAGE,
        color_filter: ColorFilter = ColorFilter.NORMAL,
        fast_resample: bool = False,
    ) -> RenderMetrics:
        """Compõe a imagem final (1 ou 2 páginas) com suporte a renderização progressiva."""
        with self._lock:
            if self._doc is None:
                raise RuntimeError("Nenhum documento aberto.")
            total_pages = int(self._doc.page_count)

        primary_img = self._render_single_page_raw(page_index, color_filter)

        if double_page and (page_index + 1) < total_pages:
            secondary_img = self._render_single_page_raw(page_index + 1, color_filter)
            composed, raw_slots = merge_double_page_spread(
                primary_img, page_index, secondary_img, page_index + 1, oriental_mode
            )
        else:
            composed = primary_img
            raw_slots = [(page_index, 0, primary_img.width, primary_img.height)]

        safe_w = max(canvas_width, 100)
        fit_ratio = compute_fit_ratio(
            composed.width, composed.height, canvas_width, canvas_height, fit_mode
        )
        scale_factor = fit_ratio * zoom_scale
        target_w = max(1, int(composed.width * scale_factor))
        target_h = max(1, int(composed.height * scale_factor))

        resized = composed.resize((target_w, target_h), self._resampling_mode(fast_resample))
        offset_x = (safe_w - target_w) // 2 if target_w < safe_w else 0
        pdf_scale = RENDER_DPI_SCALE * scale_factor

        slots = tuple(
            PageSlot(
                page_index=p_idx,
                x_start=int(raw_x * scale_factor),
                y_start=0,
                width=max(1, int(raw_w * scale_factor)),
                height=max(1, int(raw_h * scale_factor)),
                scale=pdf_scale,
            )
            for p_idx, raw_x, raw_w, raw_h in raw_slots
        )

        return RenderMetrics(
            image=resized,
            offset_x=offset_x,
            total_width=target_w,
            total_height=target_h,
            slots=slots,
        )

    def compose_continuous_view(
        self,
        center_page: int,
        canvas_width: int,
        canvas_height: int,
        zoom_scale: float,
        fit_mode: FitMode = FitMode.FIT_WIDTH,
        color_filter: ColorFilter = ColorFilter.NORMAL,
        fast_resample: bool = False,
    ) -> RenderMetrics:
        """Empilha verticalmente a página atual e até 2 adjacentes para leitura contínua."""
        with self._lock:
            if self._doc is None:
                raise RuntimeError("Nenhum documento aberto.")
            total_pages = int(self._doc.page_count)

        page_indices = [
            idx for idx in (center_page - 1, center_page, center_page + 1) if 0 <= idx < total_pages
        ]
        safe_w = max(canvas_width, 100)
        resampling = self._resampling_mode(fast_resample)

        resized_pages: list[tuple[int, Image.Image, float]] = []
        max_w = 1
        total_h = 0

        for idx in page_indices:
            raw_img = self._render_single_page_raw(idx, color_filter)
            fit_ratio = compute_fit_ratio(
                raw_img.width, raw_img.height, canvas_width, canvas_height, fit_mode
            )
            scale_factor = fit_ratio * zoom_scale
            t_w = max(1, int(raw_img.width * scale_factor))
            t_h = max(1, int(raw_img.height * scale_factor))
            resized = raw_img.resize((t_w, t_h), resampling)
            resized_pages.append((idx, resized, RENDER_DPI_SCALE * scale_factor))
            max_w = max(max_w, t_w)
            total_h += t_h

        total_h += CONTINUOUS_PAGE_GAP_PX * max(0, len(resized_pages) - 1)
        stacked = Image.new("RGB", (max_w, max(1, total_h)), (11, 11, 11))

        slots: list[PageSlot] = []
        cursor_y = 0
        for idx, page_img, pdf_scale in resized_pages:
            x_in_stack = (max_w - page_img.width) // 2
            stacked.paste(page_img, (x_in_stack, cursor_y))
            slots.append(
                PageSlot(
                    page_index=idx,
                    x_start=x_in_stack,
                    y_start=cursor_y,
                    width=page_img.width,
                    height=page_img.height,
                    scale=pdf_scale,
                )
            )
            cursor_y += page_img.height + CONTINUOUS_PAGE_GAP_PX

        offset_x = (safe_w - max_w) // 2 if max_w < safe_w else 0
        return RenderMetrics(
            image=stacked,
            offset_x=offset_x,
            total_width=max_w,
            total_height=total_h,
            slots=tuple(slots),
        )

    def get_toc(self) -> list[TocEntry]:
        """Extrai o sumário (Table of Contents) do documento atual."""
        with self._lock:
            if self._doc is None or not hasattr(self._doc, "get_toc"):
                return []
            raw_toc = self._doc.get_toc(simple=True)
            total = int(self._doc.page_count)

        entries: list[TocEntry] = []
        for item in raw_toc:
            if len(item) >= 3:
                level, title, page_1based = item[0], str(item[1]), int(item[2])
                page_0based = max(0, min(page_1based - 1, max(0, total - 1)))
                entries.append(TocEntry(level=int(level), title=title, page=page_0based))
        return entries

    def search_rects_on_page(
        self, page_index: int, term: str
    ) -> list[tuple[float, float, float, float]]:
        cleaned = term.strip()
        with self._lock:
            if self._doc is None or not cleaned:
                return []
            page = self._doc.load_page(page_index)
            rects = page.search_for(cleaned)
            return [(r.x0, r.y0, r.x1, r.y1) for r in rects]

    def search_all_pages(self, term: str) -> list[int]:
        cleaned = term.strip()
        with self._lock:
            if self._doc is None or not cleaned:
                return []
            matches: list[int] = []
            for idx in range(int(self._doc.page_count)):
                page = self._doc.load_page(idx)
                if page.search_for(cleaned):
                    matches.append(idx)
            return matches

    def extract_text_in_rect(
        self, page_index: int, pdf_rect: tuple[float, float, float, float]
    ) -> str:
        x0, y0, x1, y1 = pdf_rect
        norm_rect = (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))
        with self._lock:
            if self._doc is None:
                return ""
            page = self._doc.load_page(page_index)
            rect_arg: Any = pymupdf.Rect(*norm_rect) if pymupdf is not None else norm_rect
            if hasattr(page, "get_textbox"):
                return str(page.get_textbox(rect_arg)).strip()
            return ""
