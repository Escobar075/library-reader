"""Configurações globais, modo portátil, caminhos de cache, tema e catálogo de atalhos."""

import os
import sys
from dataclasses import dataclass
from pathlib import Path

SUPPORTED_EXTENSIONS: tuple[str, ...] = (".pdf", ".cbz", ".cbr", ".mobi", ".epub")
REFLOWABLE_EXTENSIONS: tuple[str, ...] = (".epub", ".mobi", ".html")
APP_TITLE: str = "Library Reader"
DEFAULT_WINDOW_GEOMETRY: str = "1280x900"

PORTABLE_FLAG_NAME: str = "portable.flag"
PORTABLE_DATA_ENV: str = "LIBRARY_READER_DATA_DIR"
DB_FILENAME: str = "book_progress.db"
THUMBNAIL_SIZE: tuple[int, int] = (140, 200)
SHELF_PAGE_SIZE: int = 40


def _get_runtime_root() -> Path:
    """Retorna a pasta do executável (PyInstaller) ou a raiz do projeto em desenvolvimento."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


def is_portable_mode(runtime_root: Path | None = None) -> bool:
    """Retorna True se `LIBRARY_READER_DATA_DIR` estiver definida ou `portable.flag` existir."""
    if os.environ.get(PORTABLE_DATA_ENV, "").strip():
        return True
    base = runtime_root or _get_runtime_root()
    return (base / PORTABLE_FLAG_NAME).is_file()


def resolve_data_dir(runtime_root: Path | None = None) -> str:
    """Resolve o diretório de dados (env var -> modo portátil -> ~/.library_reader)."""
    env_dir = os.environ.get(PORTABLE_DATA_ENV, "").strip()
    if env_dir:
        os.makedirs(env_dir, exist_ok=True)
        return os.path.abspath(env_dir)

    base = runtime_root or _get_runtime_root()
    if (base / PORTABLE_FLAG_NAME).is_file():
        portable_dir = base / "library_reader_data"
        portable_dir.mkdir(parents=True, exist_ok=True)
        return str(portable_dir)

    default_dir = os.path.join(os.path.expanduser("~"), ".library_reader")
    os.makedirs(default_dir, exist_ok=True)
    return default_dir


APP_DATA_DIR: str = resolve_data_dir()
THUMBNAILS_DIR: str = os.path.join(APP_DATA_DIR, "thumbnails")

# Parâmetros de renderização, zoom, reflow, cache e debounce
RENDER_DPI_SCALE: float = 2.0
MIN_ZOOM: float = 0.5
MAX_ZOOM: float = 5.0
ZOOM_STEP_FACTOR: float = 1.1
DEFAULT_EPUB_FONT_SIZE: int = 12
MIN_EPUB_FONT_SIZE: int = 8
MAX_EPUB_FONT_SIZE: int = 28
EPUB_FONT_STEP: int = 2
SEARCH_DEBOUNCE_MS: int = 300
RESIZE_DEBOUNCE_MS: int = 120
PROGRESSIVE_REFINE_MS: int = 80
CONTINUOUS_PAGE_GAP_PX: int = 14
MAX_PAGE_CACHE_SIZE: int = 20
FINGERPRINT_CHUNK_BYTES: int = 65536  # 64 KB
DEFAULT_RECENT_LIMIT: int = 5
MAX_NAV_HISTORY: int = 50
MIN_SESSION_SECONDS: int = 3


def get_db_path() -> str:
    """Retorna o caminho absoluto do banco SQLite (respeitando Modo Portátil)."""
    return os.path.join(resolve_data_dir(), DB_FILENAME)


def get_thumbnails_dir() -> str:
    """Retorna o diretório de cache de capas em miniatura, criando-o se necessário."""
    thumbs_dir = os.path.join(resolve_data_dir(), "thumbnails")
    os.makedirs(thumbs_dir, exist_ok=True)
    return thumbs_dir


def get_app_icon_path() -> str | None:
    """Resolve o caminho do ícone `.ico` tanto em desenvolvimento quanto em build PyInstaller."""
    meipass = getattr(sys, "_MEIPASS", None)
    candidates = []
    if meipass:
        candidates.append(Path(meipass) / "assets" / "library_reader.ico")
    candidates.append(Path(__file__).resolve().parents[2] / "assets" / "library_reader.ico")
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    return None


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
    items: tuple[ShortcutItem, ...]


COMMAND_CATEGORIES: tuple[ShortcutCategory, ...] = (
    ShortcutCategory(
        title="Navegação de Páginas, Abas e Livros",
        items=(
            ShortcutItem("← / →", "Voltar / Avançar página"),
            ShortcutItem("PageUp / PageDown / Space", "Voltar / Avançar página rapidamente"),
            ShortcutItem("Home / End", "Ir para a primeira / última página do livro"),
            ShortcutItem("Alt + ← / Alt + →", "Voltar / Avançar no histórico de saltos"),
            ShortcutItem(
                "Ctrl + Tab / Ctrl + Shift + Tab", "Alternar entre abas de livros abertos"
            ),
            ShortcutItem("Ctrl + W ou /", "Fechar a aba do livro atual"),
            ShortcutItem("Ctrl + ← / Ctrl + →", "Abrir livro anterior / próximo na árvore"),
            ShortcutItem("Scroll do Mouse", "Rolar página (ou avançar no Modo Contínuo)"),
            ShortcutItem("Arrastar (Botão Esq.)", "Mover (Pan) a página livremente com zoom"),
            ShortcutItem(
                'Enter (em "Ir para:")', "Saltar diretamente para o número de página digitado"
            ),
        ),
    ),
    ShortcutCategory(
        title="Visualização, Tipografia, Filtros e Zoom",
        items=(
            ShortcutItem("G", "Alternar entre Leitor e Estante Visual de Capas"),
            ShortcutItem("Ctrl + Scroll", "Aumentar / Diminuir zoom"),
            ShortcutItem("0", "Resetar zoom para 100%"),
            ShortcutItem("[ / ]", "Diminuir / Aumentar tamanho da fonte (EPUB / MOBI)"),
            ShortcutItem("W", "Alternar entre Ajustar Página e Ajustar Largura"),
            ShortcutItem("+", "Alternar entre modo 1 Página e 2 Páginas"),
            ShortcutItem("=", "Alternar sentido de leitura Ocidental / Oriental"),
            ShortcutItem("V", "Ativar / Desativar Modo Leitura Contínua (Scroll Vertical)"),
            ShortcutItem("I", "Ativar / Desativar Filtro Noturno (Inverter Cores)"),
            ShortcutItem("K", "Alternar Filtro de Cor (Normal / Noturno / Sépia / Contraste)"),
            ShortcutItem("F11", "Ativar / Desativar modo Tela Cheia"),
            ShortcutItem("Esc", "Fechar busca interna, popover, Estante ou Tela Cheia"),
        ),
    ),
    ShortcutCategory(
        title="Marca-Texto, Bookmarks, Cópia e Anotações",
        items=(
            ShortcutItem("Ctrl + F", "Abrir busca textual no livro inteiro (◀ / ▶)"),
            ShortcutItem(
                "Shift + Arrastar (Esq.)",
                "Abre menu flutuante (Copiar, Destacar em 4 cores ou Criar Nota)",
            ),
            ShortcutItem(
                "Ctrl + Shift + Arrastar", "Destacar área selecionada diretamente com marca-texto"
            ),
            ShortcutItem(
                "H / Shift + H",
                "Ativar Modo Marca-Texto direto / Alternar cor (Amarelo, Azul, Verde, Rosa)",
            ),
            ShortcutItem("Ctrl + D", "Adicionar / Remover Bookmark na página atual"),
            ShortcutItem(
                "N / T / B", "Abrir / Fechar painel lateral de Notas, Sumário ou Marcadores"
            ),
            ShortcutItem("*", "Adicionar / Remover livro atual dos Favoritos"),
            ShortcutItem(
                "Botão Direito na Página", "Criar nova anotação ancorada no ponto clicado"
            ),
            ShortcutItem("Clique no Destaque / 📝", "Remover destaque ou editar/excluir anotação"),
        ),
    ),
    ShortcutCategory(
        title="Biblioteca, Estatísticas e Sistema",
        items=(
            ShortcutItem("S", "Abrir Estatísticas de Leitura (tempo, ritmo e estimativa)"),
            ShortcutItem("Backspace", "Fechar a última pasta aberta na árvore"),
            ShortcutItem("Shift + Backspace", "Reabrir a última pasta fechada"),
            ShortcutItem("F1 ou ?", "Abrir esta janela com todos os comandos"),
        ),
    ),
)
