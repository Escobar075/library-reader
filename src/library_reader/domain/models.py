"""Modelos de domínio (DTOs e entidades imutáveis) sem dependências de UI ou SQLite."""

from dataclasses import dataclass, field

from PIL import Image

from library_reader.config import DEFAULT_EPUB_FONT_SIZE
from library_reader.domain.enums import ColorFilter, FitMode, HighlightColor


@dataclass(frozen=True)
class NoteRecord:
    """Representa uma anotação ancorada a uma página específica (coordenadas 0..1)."""

    note_id: int
    path: str
    page: int
    rel_x: float
    rel_y: float
    content: str


@dataclass(frozen=True)
class HighlightRecord:
    """Representa um destaque colorido (marca-texto) em coordenadas PDF."""

    highlight_id: int
    book_id: str
    page: int
    x0: float
    y0: float
    x1: float
    y1: float
    color: HighlightColor
    text: str
    created_at: str


@dataclass(frozen=True)
class BookmarkRecord:
    """Representa um marcador rápido (bookmark) em uma página específica."""

    bookmark_id: int
    book_id: str
    page: int
    label: str
    created_at: str


@dataclass(frozen=True)
class ReadingSessionRecord:
    """Representa uma sessão registrada de leitura ativa."""

    session_id: int
    book_id: str
    started_at: str
    ended_at: str
    duration_seconds: int
    pages_read: int


@dataclass(frozen=True)
class BookStats:
    """Estatísticas consolidadas de leitura para um livro específico."""

    book_id: str
    total_seconds: int
    total_pages_read: int
    sessions_count: int
    current_page: int
    total_pages: int

    @property
    def pages_per_hour(self) -> float:
        if self.total_seconds <= 0 or self.total_pages_read <= 0:
            return 0.0
        return (self.total_pages_read / self.total_seconds) * 3600.0

    @property
    def estimated_remaining_seconds(self) -> int | None:
        if self.total_pages <= 0 or self.pages_per_hour <= 0:
            return None
        remaining_pages = max(0, (self.total_pages - 1) - self.current_page)
        if remaining_pages == 0:
            return 0
        return int(round((remaining_pages / self.pages_per_hour) * 3600.0))


@dataclass(frozen=True)
class GlobalReadingStats:
    """Estatísticas agregadas de toda a biblioteca."""

    total_seconds: int
    total_pages_read: int
    sessions_count: int
    books_completed: int
    books_in_progress: int
    total_notes: int
    total_highlights: int
    total_bookmarks: int


@dataclass(frozen=True)
class ProgressRecord:
    """Representa o progresso de leitura salvo para um livro."""

    book_id: str
    page: int
    total_pages: int

    @property
    def is_completed(self) -> bool:
        return self.total_pages > 0 and self.page >= (self.total_pages - 1)

    @property
    def is_in_progress(self) -> bool:
        return self.total_pages > 0 and 0 < self.page < (self.total_pages - 1)

    @property
    def percent(self) -> int:
        if self.total_pages <= 0:
            return 0
        return min(100, max(0, int(round(((self.page + 1) / self.total_pages) * 100))))


@dataclass(frozen=True)
class RecentBookRecord:
    """Representa um título no histórico recente (Continuar Lendo)."""

    book_id: str
    last_abs_path: str
    title: str
    last_opened_at: str


@dataclass(frozen=True)
class ReadingPreferences:
    """Preferências de leitura memorizadas por livro ou categoria."""

    double_page_mode: bool = False
    oriental_reading_mode: bool = False
    fit_mode: FitMode = FitMode.FIT_PAGE
    color_filter: ColorFilter = ColorFilter.NORMAL
    continuous_scroll_mode: bool = False
    epub_font_size: int = DEFAULT_EPUB_FONT_SIZE


@dataclass(frozen=True)
class TocEntry:
    """Entrada do sumário (Table of Contents) de um documento."""

    level: int
    title: str
    page: int  # índice 0-based


@dataclass(frozen=True)
class PageSlot:
    """Descreve a posição exata (X e Y) de uma página dentro da imagem composta."""

    page_index: int
    x_start: int
    y_start: int
    width: int
    height: int
    scale: float


@dataclass(frozen=True)
class RenderMetrics:
    """Métricas completas de renderização e mapeamento de coordenadas no Canvas."""

    image: Image.Image
    offset_x: int
    total_width: int
    total_height: int
    slots: tuple[PageSlot, ...]


@dataclass
class TreeNodeData:
    """Representa um item (pasta ou livro) da árvore da biblioteca."""

    name: str
    full_path: str
    is_dir: bool
    is_favorite: bool = False
    progress_percent: int | None = None
    is_completed: bool = False
    is_in_progress: bool = False
    children: list["TreeNodeData"] = field(default_factory=list)

    @property
    def display_label(self) -> str:
        if self.is_dir:
            return self.name
        badges: list[str] = []
        if self.is_favorite:
            badges.append("★")
        if self.is_completed:
            badges.append("✓")
        elif self.is_in_progress and self.progress_percent is not None:
            badges.append(f"[{self.progress_percent}%]")
        prefix = f"{' '.join(badges)} " if badges else ""
        return f"{prefix}{self.name}"
