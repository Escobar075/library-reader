"""Serviço de geração e cache em disco de capas em miniatura (página 0)."""

import contextlib
import hashlib
import logging
import os
from typing import Any, cast

from PIL import Image, ImageDraw

from library_reader.config import THUMBNAIL_SIZE, get_thumbnails_dir

logger = logging.getLogger(__name__)

try:
    import pymupdf
except ImportError:  # pragma: no cover
    pymupdf = None  # type: ignore[assignment]


class ThumbnailService:
    """Gera e armazena em cache miniaturas de capa para a Estante Visual."""

    def __init__(
        self,
        cache_dir: str | None = None,
        size: tuple[int, int] = THUMBNAIL_SIZE,
        doc_opener: Any | None = None,
    ) -> None:
        self._cache_dir = cache_dir or get_thumbnails_dir()
        os.makedirs(self._cache_dir, exist_ok=True)
        self._size = size
        self._doc_opener = doc_opener

    @property
    def size(self) -> tuple[int, int]:
        return self._size

    def _cache_path(self, book_path: str) -> str:
        norm = os.path.abspath(book_path)
        try:
            mtime = int(os.path.getmtime(norm))
        except OSError:
            mtime = 0
        key = hashlib.sha256(f"{norm}:{mtime}:{self._size}".encode()).hexdigest()
        return os.path.join(self._cache_dir, f"{key}.jpg")

    def get_thumbnail(self, book_path: str) -> Image.Image:
        """Retorna a capa em cache ou gera a partir da página 0 (fallback para placeholder)."""
        cache_file = self._cache_path(book_path)
        if os.path.isfile(cache_file):
            try:
                with Image.open(cache_file) as cached:
                    return cast(Image.Image, cached.convert("RGB"))
            except OSError:
                pass

        rendered = self._render_cover_page(book_path)
        if rendered is not None:
            try:
                rendered.save(cache_file, format="JPEG", quality=82)
            except OSError:
                logger.debug("Não foi possível salvar cache de capa em %s", cache_file)
            return rendered

        return self.create_placeholder(os.path.basename(book_path))

    def _render_cover_page(self, book_path: str) -> Image.Image | None:
        if not book_path or not os.path.isfile(book_path):
            return None
        if book_path.lower().endswith(".mobi"):
            return None

        opener = self._doc_opener or (pymupdf.open if pymupdf is not None else None)
        if opener is None:
            return None

        doc = None
        try:
            doc = opener(book_path)
            if int(doc.page_count) <= 0:
                return None
            page = doc.load_page(0)
            matrix = pymupdf.Matrix(0.6, 0.6) if pymupdf is not None else (0.6, 0.6)
            pix = page.get_pixmap(matrix=matrix)
            img = Image.frombytes("RGB", (int(pix.width), int(pix.height)), pix.samples)
            img.thumbnail(self._size, Image.Resampling.LANCZOS)

            canvas = Image.new("RGB", self._size, (20, 20, 20))
            offset_x = (self._size[0] - img.width) // 2
            offset_y = (self._size[1] - img.height) // 2
            canvas.paste(img, (offset_x, offset_y))
            return canvas
        except Exception:
            logger.debug("Falha ao renderizar capa de %s", book_path, exc_info=True)
            return None
        finally:
            if doc is not None:
                with contextlib.suppress(Exception):
                    doc.close()

    def create_placeholder(self, title: str) -> Image.Image:
        """Cria uma capa estilizada quando o arquivo não fornece miniatura direta."""
        w, h = self._size
        img = Image.new("RGB", (w, h), (26, 26, 36))
        draw = ImageDraw.Draw(img)
        draw.rectangle((4, 4, w - 5, h - 5), outline=(0, 122, 204), width=2)
        ext = os.path.splitext(title)[1].upper().lstrip(".") or "BOOK"
        draw.text((14, 16), ext, fill=(0, 191, 255))
        short_name = os.path.splitext(title)[0][:18]
        draw.text((14, h // 2 - 8), short_name, fill=(230, 230, 230))
        return img
