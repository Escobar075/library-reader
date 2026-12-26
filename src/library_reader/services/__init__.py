"""Camada de serviços: renderização, filtros, varredura, capas, exportação e backup."""

from library_reader.services.backup_service import (
    export_backup_file,
    import_backup_file,
)
from library_reader.services.document_service import DocumentService
from library_reader.services.image_filters import apply_color_filter, compute_fit_ratio
from library_reader.services.library_scanner import LibraryScanner
from library_reader.services.notes_exporter import (
    format_notes_export,
    resolve_chapter_for_page,
)
from library_reader.services.thumbnail_service import ThumbnailService

__all__ = [
    "DocumentService",
    "LibraryScanner",
    "ThumbnailService",
    "apply_color_filter",
    "compute_fit_ratio",
    "export_backup_file",
    "format_notes_export",
    "import_backup_file",
    "resolve_chapter_for_page",
]
