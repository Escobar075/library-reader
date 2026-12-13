"""Configurações, constantes, modos de exibição, catálogo de comandos e tema visual."""

import os
from dataclasses import dataclass
from enum import Enum
from typing import Tuple


SUPPORTED_EXTENSIONS: Tuple[str, ...] = (".pdf", ".cbz", ".cbr", ".mobi", ".epub")
APP_TITLE: str = "Library Reader"
DEFAULT_WINDOW_GEOMETRY: str = "1280x900"

# Diretório fixo no perfil do usuário para persistência consistente
APP_DATA_DIR: str = os.path.join(os.path.expanduser("~"), ".library_reader")
DB_FILENAME: str = "book_progress.db"

# Parâmetros de renderização, zoom, cache e debounce
RENDER_DPI_SCALE: float = 2.0
MIN_ZOOM: float = 0.5
MAX_ZOOM: float = 5.0
ZOOM_STEP_FACTOR: float = 1.1
SEARCH_DEBOUNCE_MS: int = 300
RESIZE_DEBOUNCE_MS: int = 120
PROGRESSIVE_REFINE_MS: int = 80
CONTINUOUS_PAGE_GAP_PX: int = 14
MAX_PAGE_CACHE_SIZE: int = 20
FINGERPRINT_CHUNK_BYTES: int = 65536  # 64 KB


def get_db_path() -> str:
    """Retorna o caminho absoluto fixo do banco SQLite, criando a pasta se necessário."""
    os.makedirs(APP_DATA_DIR, exist_ok=True)
    return os.path.join(APP_DATA_DIR, DB_FILENAME)


class FitMode(str, Enum):
    """Modos de ajuste da página no Canvas."""

    FIT_PAGE = "fit_page"
    FIT_WIDTH = "fit_width"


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


@dataclass(frozen=True)
class ThemePalette:
    """Paleta de cores centralizada para toda a interface."""

    bg_main: str = "#0b0b0b"
    bg_side: str = "#000000"
    bg_surface: str = "#1e1e1e"
    bg_input: str = "#1a1a1a"
    bg_hover: str = "#37373d"
    accent: str = "#1b03a3"
    accent_highlight: str = "#007acc"
    text_primary: str = "#ffffff"
    text_secondary: str = "#cccccc"
    text_muted: str = "#858585"
    danger: str = "#8b0000"
    success: str = "#4caf50"
    warning: str = "#f44336"
    favorite_star: str = "#ffd700"
    note_bg: str = "#fff9c4"
    note_pin: str = "#ffeb3b"
    selection_outline: str = "#00bfff"


THEME = ThemePalette()


@dataclass(frozen=True)
class ShortcutItem:
    """Representa um comando/atalho exibido na janela de ajuda."""

    keys: str
    description: str


@dataclass(frozen=True)
class ShortcutCategory:
    """Agrupa comandos relacionados por contexto de uso."""

    title: str
    items: Tuple[ShortcutItem, ...]


COMMAND_CATEGORIES: Tuple[ShortcutCategory, ...] = (
    ShortcutCategory(
        title="Navegação de Páginas e Livros",
        items=(
            ShortcutItem("← / →", "Voltar / Avançar página"),
            ShortcutItem("Ctrl + ← / Ctrl + →", "Abrir livro anterior / próximo na árvore"),
            ShortcutItem("Scroll do Mouse", "Rolar página (ou avançar no Modo Contínuo)"),
            ShortcutItem("Arrastar (Botão Esq.)", "Mover (Pan) a página livremente com zoom"),
            ShortcutItem('Enter (em "Ir para:")', "Saltar diretamente para o número de página digitado"),
            ShortcutItem("/", "Fechar o livro atual"),
        ),
    ),
    ShortcutCategory(
        title="Visualização, Filtros e Zoom",
        items=(
            ShortcutItem("Ctrl + Scroll", "Aumentar / Diminuir zoom"),
            ShortcutItem("0", "Resetar zoom para 100%"),
            ShortcutItem("W", "Alternar entre Ajustar Página e Ajustar Largura"),
            ShortcutItem("+", "Alternar entre modo 1 Página e 2 Páginas"),
            ShortcutItem("=", "Alternar sentido de leitura Ocidental / Oriental"),
            ShortcutItem("V", "Ativar / Desativar Modo Leitura Contínua (Scroll Vertical)"),
            ShortcutItem("I", "Ativar / Desativar Filtro Noturno (Inverter Cores)"),
            ShortcutItem("K", "Alternar Filtro de Cor (Normal / Noturno / Sépia / Contraste)"),
            ShortcutItem("F11", "Ativar / Desativar modo Tela Cheia"),
            ShortcutItem("Esc", "Fechar barra de busca interna ou sair da Tela Cheia"),
        ),
    ),
    ShortcutCategory(
        title="Ferramentas de Leitura, Cópia e Anotações",
        items=(
            ShortcutItem("Ctrl + F", "Abrir busca textual no livro inteiro (◀ / ▶)"),
            ShortcutItem("Shift + Arrastar (Esq.)", "Selecionar área no Canvas e copiar texto"),
            ShortcutItem("N", "Abrir / Fechar painel lateral de Notas (com exportação)"),
            ShortcutItem("T", "Abrir / Fechar painel lateral de Sumário (Capítulos)"),
            ShortcutItem("*", "Adicionar / Remover livro atual dos Favoritos"),
            ShortcutItem("Botão Direito na Página", "Criar nova anotação ancorada no ponto clicado"),
            ShortcutItem("Clique no Ícone 📝", "Editar ou excluir uma anotação existente"),
        ),
    ),
    ShortcutCategory(
        title="Biblioteca e Sistema",
        items=(
            ShortcutItem("Backspace", "Fechar a última pasta aberta na árvore"),
            ShortcutItem("Shift + Backspace", "Reabrir a última pasta fechada"),
            ShortcutItem("F1 ou ?", "Abrir esta janela com todos os comandos"),
        ),
    ),
)
