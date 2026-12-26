"""Testes unitários de ReaderState (histórico Alt+←/→) e enums de domínio."""

from library_reader.domain.enums import (
    ColorFilter,
    FitMode,
    HighlightColor,
    LibraryFilter,
)
from library_reader.domain.models import ReadingPreferences
from library_reader.ui.state import ReaderState


def test_enum_cycles_and_labels() -> None:
    assert FitMode.FIT_PAGE.toggled() == FitMode.FIT_WIDTH
    assert FitMode.FIT_WIDTH.toggled() == FitMode.FIT_PAGE

    assert ColorFilter.NORMAL.next_filter() == ColorFilter.NIGHT
    assert ColorFilter.HIGH_CONTRAST.next_filter() == ColorFilter.NORMAL

    assert LibraryFilter.ALL.next_filter() == LibraryFilter.IN_PROGRESS
    assert LibraryFilter.FAVORITES.next_filter() == LibraryFilter.ALL

    assert HighlightColor.YELLOW.next_color() == HighlightColor.BLUE
    assert HighlightColor.PINK.next_color() == HighlightColor.YELLOW


def test_reader_state_preferences_and_nav_history() -> None:
    state = ReaderState()
    prefs = ReadingPreferences(
        double_page_mode=True,
        oriental_reading_mode=True,
        fit_mode=FitMode.FIT_WIDTH,
        color_filter=ColorFilter.SEPIA,
        continuous_scroll_mode=False,
        epub_font_size=18,
    )
    state.apply_preferences(prefs)
    assert state.to_preferences() == prefs

    # Simula saltos: pág 0 -> 15 -> 42
    state.page_num = 0
    state.record_jump(0, 15)
    state.page_num = 15
    state.record_jump(15, 42)
    state.page_num = 42

    back_1 = state.navigate_back()
    assert back_1 == 15
    state.page_num = back_1

    back_2 = state.navigate_back()
    assert back_2 == 0
    state.page_num = back_2
    assert state.navigate_back() is None

    fwd_1 = state.navigate_forward()
    assert fwd_1 == 15
    state.page_num = fwd_1
    assert state.navigate_forward() == 42
