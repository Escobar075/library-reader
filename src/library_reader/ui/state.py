"""Estado consolidado da sessão de leitura, modo estante, analytics e histórico."""

from dataclasses import dataclass, field
from datetime import datetime, timezone

from library_reader.config import DEFAULT_EPUB_FONT_SIZE, MAX_NAV_HISTORY
from library_reader.domain.enums import (
    ColorFilter,
    FitMode,
    HighlightColor,
    LibraryFilter,
)
from library_reader.domain.models import ReadingPreferences


@dataclass
class ReaderState:
    """Agrupa o estado mutável da sessão de leitura, estante, analytics e saltos."""

    base_path: str = ""
    current_book_id: str = ""
    page_num: int = 0
    zoom_scale: float = 1.0
    fit_mode: FitMode = FitMode.FIT_PAGE
    color_filter: ColorFilter = ColorFilter.NORMAL
    double_page_mode: bool = False
    oriental_reading_mode: bool = False
    continuous_scroll_mode: bool = False
    epub_font_size: int = DEFAULT_EPUB_FONT_SIZE
    highlight_mode: bool = False
    highlight_color: HighlightColor = HighlightColor.YELLOW
    library_filter: LibraryFilter = LibraryFilter.ALL
    is_fullscreen: bool = False
    shelf_view_active: bool = False

    show_right_panel: bool = False
    right_panel_tab: str = "notes"
    show_search_bar: bool = False
    book_search_term: str = ""
    book_search_pages: list[int] = field(default_factory=list)
    book_search_cursor: int = -1

    nav_back_stack: list[int] = field(default_factory=list)
    nav_forward_stack: list[int] = field(default_factory=list)

    # Rastreamento da sessão de leitura ativa
    session_started_at: datetime | None = None
    session_pages_turned: int = 0

    def to_preferences(self) -> ReadingPreferences:
        return ReadingPreferences(
            double_page_mode=self.double_page_mode,
            oriental_reading_mode=self.oriental_reading_mode,
            fit_mode=self.fit_mode,
            color_filter=self.color_filter,
            continuous_scroll_mode=self.continuous_scroll_mode,
            epub_font_size=self.epub_font_size,
        )

    def apply_preferences(self, prefs: ReadingPreferences) -> None:
        self.double_page_mode = prefs.double_page_mode
        self.oriental_reading_mode = prefs.oriental_reading_mode
        self.fit_mode = prefs.fit_mode
        self.color_filter = prefs.color_filter
        self.continuous_scroll_mode = prefs.continuous_scroll_mode
        self.epub_font_size = prefs.epub_font_size

    def reset_book_search(self) -> None:
        self.book_search_term = ""
        self.book_search_pages.clear()
        self.book_search_cursor = -1

    def reset_nav_history(self) -> None:
        self.nav_back_stack.clear()
        self.nav_forward_stack.clear()

    def record_jump(self, from_page: int, to_page: int) -> None:
        if from_page == to_page:
            return
        if not self.nav_back_stack or self.nav_back_stack[-1] != from_page:
            self.nav_back_stack.append(from_page)
            if len(self.nav_back_stack) > MAX_NAV_HISTORY:
                self.nav_back_stack.pop(0)
        self.nav_forward_stack.clear()

    def navigate_back(self) -> int | None:
        if not self.nav_back_stack:
            return None
        target = self.nav_back_stack.pop()
        self.nav_forward_stack.append(self.page_num)
        return target

    def navigate_forward(self) -> int | None:
        if not self.nav_forward_stack:
            return None
        target = self.nav_forward_stack.pop()
        self.nav_back_stack.append(self.page_num)
        return target

    def start_reading_session(self) -> None:
        self.session_started_at = datetime.now(timezone.utc)
        self.session_pages_turned = 0

    def register_pages_turned(self, count: int = 1) -> None:
        if self.session_started_at is not None and count > 0:
            self.session_pages_turned += count

    def finish_reading_session(self) -> tuple[str, str, int, int] | None:
        """Encerra a sessão atual e retorna (started_iso, ended_iso, duration_s, pages)."""
        if self.session_started_at is None:
            return None
        ended = datetime.now(timezone.utc)
        duration = max(0, int((ended - self.session_started_at).total_seconds()))
        result = (
            self.session_started_at.isoformat(),
            ended.isoformat(),
            duration,
            self.session_pages_turned,
        )
        self.session_started_at = None
        self.session_pages_turned = 0
        return result
