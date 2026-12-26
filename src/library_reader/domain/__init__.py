"""Camada de domínio: enums, modelos imutáveis e contratos."""

from library_reader.domain.enums import (
    ColorFilter,
    FitMode,
    HighlightColor,
    LibraryFilter,
)
from library_reader.domain.models import (
    BookmarkRecord,
    BookStats,
    GlobalReadingStats,
    HighlightRecord,
    NoteRecord,
    PageSlot,
    ProgressRecord,
    ReadingPreferences,
    ReadingSessionRecord,
    RecentBookRecord,
    RenderMetrics,
    TocEntry,
    TreeNodeData,
)

__all__ = [
    "BookStats",
    "BookmarkRecord",
    "ColorFilter",
    "FitMode",
    "GlobalReadingStats",
    "HighlightColor",
    "HighlightRecord",
    "LibraryFilter",
    "NoteRecord",
    "PageSlot",
    "ProgressRecord",
    "ReadingPreferences",
    "ReadingSessionRecord",
    "RecentBookRecord",
    "RenderMetrics",
    "TocEntry",
    "TreeNodeData",
]
