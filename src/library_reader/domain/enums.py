"""Enumerações de domínio do Library Reader."""

from enum import Enum


class FitMode(str, Enum):
    """Modos de ajuste da página no Canvas."""

    FIT_PAGE = "fit_page"
    FIT_WIDTH = "fit_width"

    def toggled(self) -> "FitMode":
        return FitMode.FIT_WIDTH if self == FitMode.FIT_PAGE else FitMode.FIT_PAGE

    @property
    def label(self) -> str:
        return "Ajustar Largura" if self == FitMode.FIT_WIDTH else "Ajustar Página"


class ColorFilter(str, Enum):
    """Filtros de cor aplicados às páginas renderizadas."""

    NORMAL = "normal"
    NIGHT = "night"
    SEPIA = "sepia"
    HIGH_CONTRAST = "high_contrast"

    @property
    def label(self) -> str:
        labels = {
            ColorFilter.NORMAL: "Normal",
            ColorFilter.NIGHT: "Noturno",
            ColorFilter.SEPIA: "Sépia",
            ColorFilter.HIGH_CONTRAST: "Contraste",
        }
        return labels[self]

    def next_filter(self) -> "ColorFilter":
        order = (
            ColorFilter.NORMAL,
            ColorFilter.NIGHT,
            ColorFilter.SEPIA,
            ColorFilter.HIGH_CONTRAST,
        )
        return order[(order.index(self) + 1) % len(order)]


class LibraryFilter(str, Enum):
    """Filtros rápidos de status de leitura na barra lateral."""

    ALL = "all"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAVORITES = "favorites"

    @property
    def button_label(self) -> str:
        labels = {
            LibraryFilter.ALL: "📚 Filtro: Todos",
            LibraryFilter.IN_PROGRESS: "📖 Filtro: Em Andamento",
            LibraryFilter.COMPLETED: "✓ Filtro: Concluídos",
            LibraryFilter.FAVORITES: "⭐ Filtro: Favoritos",
        }
        return labels[self]

    def next_filter(self) -> "LibraryFilter":
        order = (
            LibraryFilter.ALL,
            LibraryFilter.IN_PROGRESS,
            LibraryFilter.COMPLETED,
            LibraryFilter.FAVORITES,
        )
        return order[(order.index(self) + 1) % len(order)]


class HighlightColor(str, Enum):
    """Cores disponíveis para marca-texto persistente no Canvas."""

    YELLOW = "yellow"
    BLUE = "blue"
    GREEN = "green"
    PINK = "pink"

    @property
    def label(self) -> str:
        labels = {
            HighlightColor.YELLOW: "Amarelo",
            HighlightColor.BLUE: "Azul",
            HighlightColor.GREEN: "Verde",
            HighlightColor.PINK: "Rosa",
        }
        return labels[self]

    @property
    def hex_fill(self) -> str:
        fills = {
            HighlightColor.YELLOW: "#ffeb3b",
            HighlightColor.BLUE: "#4fc3f7",
            HighlightColor.GREEN: "#81c784",
            HighlightColor.PINK: "#f48fb1",
        }
        return fills[self]

    @property
    def hex_outline(self) -> str:
        outlines = {
            HighlightColor.YELLOW: "#fbc02d",
            HighlightColor.BLUE: "#0288d1",
            HighlightColor.GREEN: "#388e3c",
            HighlightColor.PINK: "#c2185b",
        }
        return outlines[self]

    def next_color(self) -> "HighlightColor":
        order = (
            HighlightColor.YELLOW,
            HighlightColor.BLUE,
            HighlightColor.GREEN,
            HighlightColor.PINK,
        )
        return order[(order.index(self) + 1) % len(order)]
