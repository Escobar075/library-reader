"""Controlador principal (orquestrador enxuto) da interface do Library Reader."""

import logging
import os
import threading
import tkinter as tk
from collections.abc import Callable
from tkinter import filedialog, messagebox, ttk

from library_reader.config import (
    APP_TITLE,
    DEFAULT_RECENT_LIMIT,
    DEFAULT_WINDOW_GEOMETRY,
    EPUB_FONT_STEP,
    MAX_ZOOM,
    MIN_SESSION_SECONDS,
    MIN_ZOOM,
    PROGRESSIVE_REFINE_MS,
    SEARCH_DEBOUNCE_MS,
    THEME,
    ZOOM_STEP_FACTOR,
    get_db_path,
)
from library_reader.domain.enums import ColorFilter, LibraryFilter
from library_reader.domain.models import (
    HighlightRecord,
    NoteRecord,
    RecentBookRecord,
    TreeNodeData,
)
from library_reader.domain.protocols import LibraryRepositoryProtocol
from library_reader.infrastructure.repository import LibraryRepository
from library_reader.services.backup_service import (
    export_backup_file,
    import_backup_file,
)
from library_reader.services.document_service import DocumentService
from library_reader.services.library_scanner import LibraryScanner
from library_reader.services.notes_exporter import (
    format_notes_export,
    resolve_chapter_for_page,
)
from library_reader.services.thumbnail_service import ThumbnailService
from library_reader.ui.canvas_controller import CanvasController
from library_reader.ui.dialogs import (
    InBookSearchBar,
    NoteEditorDialog,
    ShortcutsDialog,
)
from library_reader.ui.right_panel import RightSidebarPanel
from library_reader.ui.shelf_view import ShelfGridView
from library_reader.ui.sidebar import LibrarySidebar
from library_reader.ui.state import ReaderState
from library_reader.ui.stats_dialog import ReadingStatsDialog
from library_reader.ui.status_bar import FooterStatusBar

logger = logging.getLogger(__name__)


class LibraryReaderApp:
    """Orquestra UI, serviços e repositório delegando geometria do Canvas ao CanvasController."""

    def __init__(
        self,
        root: tk.Tk,
        repo: LibraryRepositoryProtocol | None = None,
        doc_service: DocumentService | None = None,
        scanner: LibraryScanner | None = None,
        thumbnail_service: ThumbnailService | None = None,
    ) -> None:
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry(DEFAULT_WINDOW_GEOMETRY)

        self.repo: LibraryRepositoryProtocol = repo or LibraryRepository(get_db_path())
        self.doc_service = doc_service or DocumentService()
        self.scanner = scanner or LibraryScanner()
        self.thumbnail_service = thumbnail_service or ThumbnailService()
        self.state = ReaderState()
        self._last_scanned_nodes: list[TreeNodeData] = []

        self._search_job: str | None = None
        self._refine_job: str | None = None
        self._scan_request_id: int = 0
        self._opened_folders_stack: list[str] = []
        self._closed_folders_stack: list[str] = []
        self._recent_books: list[RecentBookRecord] = []
        self._shortcuts_dialog: ShortcutsDialog | None = None

        self._setup_styles()
        self._setup_ui()
        self._setup_bindings()

        self.root.update_idletasks()
        self._restore_last_session()

    # -------------------------------------------------------------------------
    # Estilos e Montagem de Interface
    # -------------------------------------------------------------------------
    def _setup_styles(self) -> None:
        style = ttk.Style()
        style.theme_use("clam")
        style.configure(
            "Treeview",
            background=THEME.bg_side,
            foreground=THEME.text_secondary,
            fieldbackground=THEME.bg_side,
            borderwidth=0,
            font=("Segoe UI", 9),
            rowheight=28,
        )
        style.map(
            "Treeview",
            background=[("selected", THEME.accent_highlight)],
            foreground=[("selected", THEME.text_primary)],
        )
        style.configure(
            "Treeview.Heading",
            background=THEME.bg_side,
            foreground=THEME.text_primary,
            borderwidth=0,
        )
        style.configure(
            "TProgressbar",
            thickness=4,
            troughcolor="#333333",
            background=THEME.accent_highlight,
            borderwidth=0,
        )

    def _setup_ui(self) -> None:
        self.sidebar = LibrarySidebar(
            self.root,
            on_select_library=self.select_library,
            on_recent_selected=self._on_recent_selected,
            on_category_change=self.refresh_tree,
            on_search_change=self._on_library_filter_change,
            on_cycle_filter=self.cycle_library_filter,
            on_close_book=self.close_book,
            on_tree_select=self._on_tree_select,
            on_folder_open=self._on_folder_open,
        )
        self.sidebar.pack(side=tk.LEFT, fill=tk.Y)

        self.main_frame = tk.Frame(self.root, bg=THEME.bg_main)
        self.main_frame.pack(side=tk.RIGHT, expand=True, fill=tk.BOTH)

        self._build_top_bar()
        self.in_book_search_bar = InBookSearchBar(
            self.main_frame,
            on_search=self.execute_in_book_search,
            on_prev=self.prev_search_match,
            on_next=self.next_search_match,
            on_close=self.close_in_book_search,
        )

        self.content_layout = tk.Frame(self.main_frame, bg=THEME.bg_main)
        self.content_layout.pack(expand=True, fill=tk.BOTH)

        self.canvas_ctrl = CanvasController(
            self.content_layout,
            on_resize=lambda: self.show_page(fast=False),
            on_continuous_page_change=self._on_continuous_page_change,
            on_extract_text=self.doc_service.extract_text_in_rect,
            on_text_copied=self._on_text_copied,
            on_create_highlight=self._create_highlight,
            on_delete_highlight_request=self._confirm_delete_highlight,
            on_create_note_request=self._open_create_note_dialog,
            on_edit_note_request=self._open_edit_note_dialog,
            is_document_open=lambda: self.doc_service.is_open,
            is_continuous_mode=lambda: self.state.continuous_scroll_mode,
            is_highlight_mode=lambda: self.state.highlight_mode,
            get_highlight_outline_color=lambda: self.state.highlight_color.hex_fill,
        )
        self.canvas_ctrl.pack(side=tk.LEFT, expand=True, fill=tk.BOTH)

        self.shelf_view = ShelfGridView(
            self.content_layout,
            thumbnail_service=self.thumbnail_service,
            on_open_book=self._open_book_from_shelf,
            on_close_shelf=self.close_shelf_view,
        )

        self.right_panel = RightSidebarPanel(
            self.content_layout,
            on_switch_tab=self.open_right_panel,
            on_select_note_page=self._jump_to_page_index,
            on_select_toc_page=self._jump_to_page_index,
            on_select_bookmark_page=self._jump_to_page_index,
            on_toggle_bookmark_current=self.toggle_bookmark_current_page,
            on_export_notes=self.export_notes,
        )

        self.status_bar = FooterStatusBar(
            self.main_frame,
            on_jump_to_page=self._on_jump_to_page_input,
        )
        self.status_bar.pack(side=tk.BOTTOM, fill=tk.X)

    def _build_top_bar(self) -> None:
        self.top_bar = tk.Frame(self.main_frame, bg=THEME.bg_main, height=50)
        self.top_bar.pack(side=tk.TOP, fill=tk.X)
        self.top_bar.pack_propagate(False)

        self.btn_menu = tk.Button(
            self.top_bar,
            text="⚙️ CONFIGURAÇÕES",
            command=self.show_settings_menu,
            bg=THEME.bg_main,
            fg=THEME.text_primary,
            font=("Segoe UI", 9, "bold"),
            bd=0,
            cursor="hand2",
        )
        self.btn_menu.pack(side=tk.LEFT, padx=14, fill=tk.Y)

        self.btn_search_toggle = tk.Button(
            self.top_bar,
            text="🔍 Buscar (Ctrl+F)",
            command=self.open_in_book_search,
            bg=THEME.bg_main,
            fg=THEME.text_secondary,
            font=("Segoe UI", 9),
            bd=0,
            cursor="hand2",
        )
        self.btn_search_toggle.pack(side=tk.LEFT, padx=8, fill=tk.Y)

        self.btn_color_filter = tk.Button(
            self.top_bar,
            text="🎨 Cor: Normal (K)",
            command=self.cycle_color_filter,
            bg=THEME.bg_main,
            fg=THEME.text_secondary,
            font=("Segoe UI", 9),
            bd=0,
            cursor="hand2",
        )
        self.btn_color_filter.pack(side=tk.LEFT, padx=8, fill=tk.Y)

        self.btn_highlight_mode = tk.Button(
            self.top_bar,
            text="🖍️ Destaque: OFF (H)",
            command=self.toggle_highlight_mode,
            bg=THEME.bg_main,
            fg=THEME.text_secondary,
            font=("Segoe UI", 9),
            bd=0,
            cursor="hand2",
        )
        self.btn_highlight_mode.pack(side=tk.LEFT, padx=8, fill=tk.Y)

        self.btn_shelf_toggle = tk.Button(
            self.top_bar,
            text="🖼️ Estante (G)",
            command=self.toggle_shelf_view,
            bg=THEME.bg_main,
            fg=THEME.text_secondary,
            font=("Segoe UI", 9),
            bd=0,
            cursor="hand2",
        )
        self.btn_shelf_toggle.pack(side=tk.LEFT, padx=8, fill=tk.Y)

        self.btn_shortcuts = tk.Button(
            self.top_bar,
            text="⌨️ Comandos (F1)",
            command=self.show_shortcuts_dialog,
            bg=THEME.bg_main,
            fg=THEME.text_secondary,
            font=("Segoe UI", 9),
            bd=0,
            cursor="hand2",
        )
        self.btn_shortcuts.pack(side=tk.LEFT, padx=8, fill=tk.Y)

        self.fav_button = tk.Button(
            self.top_bar,
            text="☆",
            command=self.toggle_favorite,
            bg=THEME.bg_main,
            fg=THEME.favorite_star,
            font=("Arial", 20),
            bd=0,
            cursor="hand2",
        )
        self.fav_button.pack(side=tk.RIGHT, padx=(6, 20))

        self.bookmark_button = tk.Button(
            self.top_bar,
            text="🔖",
            command=self.toggle_bookmark_current_page,
            bg=THEME.bg_main,
            fg=THEME.text_muted,
            font=("Segoe UI", 14),
            bd=0,
            cursor="hand2",
        )
        self.bookmark_button.pack(side=tk.RIGHT, padx=6)

    # -------------------------------------------------------------------------
    # Atalhos Globais
    # -------------------------------------------------------------------------
    def _is_typing_in_input(self) -> bool:
        return isinstance(self.root.focus_get(), (tk.Entry, tk.Text, ttk.Combobox))

    def _guard_shortcut(self, callback: Callable[[], None]) -> Callable[[tk.Event], None]:
        def handler(_event: tk.Event) -> None:
            if not self._is_typing_in_input():
                callback()

        return handler

    def _setup_bindings(self) -> None:
        guarded = {
            "<Right>": self.next_page,
            "<Left>": self.prev_page,
            "<Next>": self.next_page,
            "<Prior>": self.prev_page,
            "<space>": self.next_page,
            "<Home>": self.first_page,
            "<End>": self.last_page,
            "<asterisk>": self.toggle_favorite,
            "<plus>": self.toggle_page_mode,
            "<equal>": self.toggle_reading_direction,
            "</>": self.close_book,
            "0": self.reset_zoom,
            "[": lambda: self.adjust_epub_font_size(-EPUB_FONT_STEP),
            "]": lambda: self.adjust_epub_font_size(EPUB_FONT_STEP),
            "g": self.toggle_shelf_view,
            "s": self.show_stats_dialog,
            "h": self.toggle_highlight_mode,
            "H": self.cycle_highlight_color,
            "w": self.toggle_fit_mode,
            "v": self.toggle_continuous_mode,
            "i": self.toggle_night_filter,
            "k": self.cycle_color_filter,
            "t": lambda: self.toggle_right_panel("toc"),
            "n": lambda: self.toggle_right_panel("notes"),
            "b": lambda: self.toggle_right_panel("bookmarks"),
            "?": self.show_shortcuts_dialog,
            "<BackSpace>": self.close_last_folder,
            "<Shift-BackSpace>": self.reopen_last_folder,
        }
        for key, fn in guarded.items():
            self.root.bind(key, self._guard_shortcut(fn))

        self.root.bind("<F1>", lambda _e: self.show_shortcuts_dialog())
        self.root.bind("<Control-f>", lambda _e: self.open_in_book_search())
        self.root.bind("<Control-F>", lambda _e: self.open_in_book_search())
        self.root.bind("<Control-d>", lambda _e: self.toggle_bookmark_current_page())
        self.root.bind("<Control-D>", lambda _e: self.toggle_bookmark_current_page())
        self.root.bind("<Alt-Left>", lambda _e: self.navigate_history_back())
        self.root.bind("<Alt-Right>", lambda _e: self.navigate_history_forward())
        self.root.bind("<F11>", lambda _e: self.toggle_fullscreen())
        self.root.bind("<Escape>", self._on_escape_pressed)
        self.root.bind("<Control-Right>", lambda _e: self.next_file())
        self.root.bind("<Control-Left>", lambda _e: self.prev_file())
        self.root.bind("<Control-MouseWheel>", self._on_zoom)
        self.root.protocol("WM_DELETE_WINDOW", self.on_exit)

    def _on_escape_pressed(self, _event: tk.Event) -> None:
        if self.state.shelf_view_active:
            self.close_shelf_view()
        elif self.state.show_search_bar:
            self.close_in_book_search()
        elif self.state.is_fullscreen:
            self.toggle_fullscreen()

    def on_exit(self) -> None:
        self.close_book()
        self.doc_service.shutdown()
        self.repo.close()
        self.root.destroy()

    # -------------------------------------------------------------------------
    # Biblioteca, Recentes e Navegação de Pastas
    # -------------------------------------------------------------------------
    def _restore_last_session(self) -> None:
        self._refresh_recent_books_ui()
        last_lib = self.repo.get_setting("last_library")
        if last_lib and os.path.isdir(last_lib):
            self.state.base_path = last_lib
            self.sidebar.set_categories(self.scanner.list_categories(last_lib))
            self.refresh_tree()

        last_book = self.repo.get_setting("last_book")
        if last_book and os.path.exists(last_book):
            self.open_book(last_book)

    def _refresh_recent_books_ui(self) -> None:
        self._recent_books = [
            rec
            for rec in self.repo.get_recent_books(limit=DEFAULT_RECENT_LIMIT)
            if os.path.exists(rec.last_abs_path)
        ]
        labels: list[str] = []
        for rec in self._recent_books:
            prog = self.repo.get_progress_record(rec.book_id)
            suffix = ""
            if prog and prog.is_completed:
                suffix = " ✓"
            elif prog and prog.total_pages > 0:
                suffix = f" [{prog.percent}%]"
            labels.append(f"{rec.title}{suffix}")
        self.sidebar.set_recent_entries(labels)

    def _on_recent_selected(self, idx: int) -> None:
        if 0 <= idx < len(self._recent_books):
            self.open_book(self._recent_books[idx].last_abs_path)
            self.canvas_ctrl.focus_canvas()

    def select_library(self) -> None:
        selected_dir = filedialog.askdirectory()
        if not selected_dir:
            return
        self.state.base_path = selected_dir
        self.repo.set_setting("last_library", selected_dir)
        self.sidebar.set_categories(self.scanner.list_categories(selected_dir))
        self.refresh_tree()

    def cycle_library_filter(self) -> None:
        self.state.library_filter = self.state.library_filter.next_filter()
        self.sidebar.set_filter_button(self.state.library_filter)
        self.refresh_tree()

    def refresh_tree(self) -> None:
        query = self.sidebar.search_var.get().strip().lower()
        self._scan_request_id += 1
        request_id = self._scan_request_id

        progress_map = self.repo.get_all_progress_map()
        favorite_keys = set(self.repo.list_favorite_keys())

        if not self.state.base_path:
            self._populate_favorites_without_library(query)
            return

        category = self.sidebar.cat_filter.get()
        scan_root = (
            os.path.join(self.state.base_path, category)
            if category and category != "Tudo"
            else self.state.base_path
        )
        active_filter = self.state.library_filter
        base_snapshot = self.state.base_path
        known_books = self.repo.get_known_book_lookup_map()

        def key_resolver(abs_p: str) -> str | None:
            norm = os.path.abspath(abs_p)
            if norm in known_books:
                return known_books[norm]
            try:
                rel = os.path.relpath(norm, base_snapshot).replace("\\", "/")
                if rel in known_books:
                    return known_books[rel]
            except ValueError:
                pass
            return norm

        self.sidebar.set_loading()

        def worker() -> None:
            nodes, total_found = self.scanner.scan_directory(
                scan_root,
                search_term=query,
                favorite_keys=favorite_keys,
                progress_map=progress_map,
                key_resolver=key_resolver,
                library_filter=active_filter,
            )
            self.root.after(
                0,
                lambda: self._apply_scan_results(
                    request_id, nodes, total_found, query, active_filter
                ),
            )

        threading.Thread(target=worker, daemon=True, name="library-scan").start()

    def _populate_favorites_without_library(self, query: str) -> None:
        self.sidebar.tree.delete(*self.sidebar.tree.get_children())
        total = 0
        if self.state.library_filter == LibraryFilter.FAVORITES:
            for fav_path in self.repo.list_favorite_paths():
                if os.path.exists(fav_path) and (
                    not query or query in os.path.basename(fav_path).lower()
                ):
                    self.sidebar.tree.insert(
                        "", "end", text=f"★ {os.path.basename(fav_path)}", values=(fav_path,)
                    )
                    total += 1
        self.sidebar.set_search_count(total, query)

    def _apply_scan_results(
        self,
        request_id: int,
        nodes: list[TreeNodeData],
        total_found: int,
        query: str,
        active_filter: LibraryFilter,
    ) -> None:
        if request_id != self._scan_request_id:
            return
        self._last_scanned_nodes = nodes
        expand = bool(query) or active_filter != LibraryFilter.ALL
        self.sidebar.populate_tree(nodes, expand_all=expand)
        self.sidebar.set_search_count(total_found, query)
        if self.state.shelf_view_active:
            self.shelf_view.load_books(nodes)

    def _on_library_filter_change(self) -> None:
        if self._search_job is not None:
            self.root.after_cancel(self._search_job)
        self._search_job = self.root.after(SEARCH_DEBOUNCE_MS, self.refresh_tree)

    def _on_tree_select(self) -> None:
        selection = self.sidebar.tree.selection()
        if not selection:
            return
        values = self.sidebar.tree.item(selection[0], "values")
        if values and self.scanner.is_supported_book(values[0]):
            self.open_book(values[0])
            self.canvas_ctrl.focus_canvas()

    def _collect_visible_book_items(self, parent: str = "") -> list[str]:
        items: list[str] = []
        for child in self.sidebar.tree.get_children(parent):
            values = self.sidebar.tree.item(child, "values")
            if values and self.scanner.is_supported_book(values[0]):
                items.append(child)
            if self.sidebar.tree.item(child, "open"):
                items.extend(self._collect_visible_book_items(child))
        return items

    def next_file(self) -> None:
        visible = self._collect_visible_book_items()
        if not visible:
            return
        current = self.sidebar.tree.selection()
        if not current or current[0] not in visible:
            target = visible[0]
        else:
            idx = visible.index(current[0])
            if idx + 1 >= len(visible):
                return
            target = visible[idx + 1]
        self.sidebar.tree.selection_set(target)
        self.sidebar.tree.see(target)
        self._on_tree_select()

    def prev_file(self) -> None:
        visible = self._collect_visible_book_items()
        current = self.sidebar.tree.selection()
        if not visible or not current or current[0] not in visible:
            return
        idx = visible.index(current[0])
        if idx - 1 < 0:
            return
        target = visible[idx - 1]
        self.sidebar.tree.selection_set(target)
        self.sidebar.tree.see(target)
        self._on_tree_select()

    def close_last_folder(self) -> None:
        if not self._opened_folders_stack:
            return
        folder_id = self._opened_folders_stack.pop()
        if self.sidebar.tree.exists(folder_id):
            self.sidebar.tree.item(folder_id, open=False)
            self._closed_folders_stack.append(folder_id)
            self.sidebar.tree.selection_set(folder_id)
            self.sidebar.tree.see(folder_id)

    def reopen_last_folder(self) -> None:
        if not self._closed_folders_stack:
            return
        folder_id = self._closed_folders_stack.pop()
        if self.sidebar.tree.exists(folder_id):
            self.sidebar.tree.item(folder_id, open=True)
            self._opened_folders_stack.append(folder_id)
            self.sidebar.tree.selection_set(folder_id)
            self.sidebar.tree.see(folder_id)

    def _on_folder_open(self) -> None:
        item_id = self.sidebar.tree.focus()
        if item_id and self.sidebar.tree.get_children(item_id):
            if item_id not in self._opened_folders_stack:
                self._opened_folders_stack.append(item_id)
            if item_id in self._closed_folders_stack:
                self._closed_folders_stack.remove(item_id)

    # -------------------------------------------------------------------------
    # Preferências, Abertura e Renderização
    # -------------------------------------------------------------------------
    def _infer_book_category(self, book_path: str) -> str:
        if not self.state.base_path or not book_path:
            return ""
        try:
            rel = os.path.relpath(os.path.abspath(book_path), os.path.abspath(self.state.base_path))
            parts = rel.replace("\\", "/").split("/")
            if len(parts) > 1 and not parts[0].startswith(".."):
                return parts[0]
        except ValueError:
            pass
        return ""

    def _persist_current_book_preferences(self) -> None:
        if self.state.current_book_id:
            self.repo.save_preferences(
                f"book:{self.state.current_book_id}", self.state.to_preferences()
            )

    def save_preferences_for_current_category(self) -> None:
        if not self.doc_service.is_open:
            return
        category = self._infer_book_category(self.doc_service.file_path)
        if not category:
            messagebox.showinfo(
                "Categoria",
                "Este livro está na raiz da biblioteca (sem subpasta de categoria).",
            )
            return
        self.repo.save_preferences(f"cat:{category.lower()}", self.state.to_preferences())
        self.status_bar.show_toast(f"✓ Preferências salvas para '{category}'")

    def open_book(self, path: str) -> None:
        if not path or not os.path.exists(path):
            return
        try:
            self.close_book()
            book_id = self.repo.resolve_book_id(path, self.state.base_path)
            category = self._infer_book_category(path)
            saved_prefs = self.repo.get_preferences(book_id, category)
            if saved_prefs is not None:
                self.state.apply_preferences(saved_prefs)

            self.doc_service.open_document(path, font_size=self.state.epub_font_size)
            self.state.current_book_id = book_id
            self.state.reset_nav_history()
            self.state.start_reading_session()
            self.repo.set_setting("last_book", os.path.abspath(path))
            self.repo.record_recent_book(book_id, path)

            is_fav = self.repo.is_favorite(book_id)
            self.fav_button.config(text="★" if is_fav else "☆")

            self.state.page_num = min(
                self.repo.get_progress(book_id),
                max(0, self.doc_service.page_count - 1),
            )
            self.state.zoom_scale = 1.0

            self._refresh_notes_sidebar()
            self._refresh_bookmarks_sidebar()
            self.right_panel.set_toc(self.doc_service.get_toc())
            self._refresh_recent_books_ui()
            self.show_page(fast=False, align_continuous_to_current=True)
            self.root.title(f"{APP_TITLE} — {os.path.basename(path)}")
        except Exception as exc:
            logger.exception("Falha ao abrir documento: %s", path)
            messagebox.showerror("Erro ao Abrir", f"Não foi possível abrir o arquivo:\n{exc}")

    def close_book(self) -> None:
        if self._refine_job is not None:
            self.root.after_cancel(self._refine_job)
            self._refine_job = None

        if self.doc_service.is_open:
            self._flush_reading_session()
            if self.state.current_book_id:
                self.repo.save_progress(
                    self.state.current_book_id,
                    self.state.page_num,
                    self.doc_service.page_count,
                )
            self.doc_service.close()

        self.state.current_book_id = ""
        self.state.reset_book_search()
        self.state.reset_nav_history()
        self.canvas_ctrl.clear()
        self.right_panel.clear()
        self.fav_button.config(text="☆")
        self.bookmark_button.config(fg=THEME.text_muted)
        self.root.title(APP_TITLE)
        self._update_status_bar()
        self.refresh_tree()

    def show_page(self, fast: bool = False, align_continuous_to_current: bool = False) -> None:
        if not self.doc_service.is_open:
            return
        if self._refine_job is not None:
            self.root.after_cancel(self._refine_job)
            self._refine_job = None

        try:
            self.root.update_idletasks()
            vp_w, vp_h = self.canvas_ctrl.viewport_size
            if self.state.continuous_scroll_mode:
                metrics = self.doc_service.compose_continuous_view(
                    center_page=self.state.page_num,
                    canvas_width=vp_w,
                    canvas_height=vp_h,
                    zoom_scale=self.state.zoom_scale,
                    fit_mode=self.state.fit_mode,
                    color_filter=self.state.color_filter,
                    fast_resample=fast,
                )
            else:
                metrics = self.doc_service.compose_view(
                    page_index=self.state.page_num,
                    canvas_width=vp_w,
                    canvas_height=vp_h,
                    zoom_scale=self.state.zoom_scale,
                    double_page=self.state.double_page_mode,
                    oriental_mode=self.state.oriental_reading_mode,
                    fit_mode=self.state.fit_mode,
                    color_filter=self.state.color_filter,
                    fast_resample=fast,
                )

            self.canvas_ctrl.render(metrics)
            if self.state.continuous_scroll_mode and align_continuous_to_current:
                self.canvas_ctrl.scroll_to_page_slot(self.state.page_num)

            self._update_status_bar()
            if self.state.current_book_id:
                self.repo.save_progress(
                    self.state.current_book_id,
                    self.state.page_num,
                    self.doc_service.page_count,
                )

            visible_pages = [slot.page_index for slot in metrics.slots]
            if self.state.current_book_id:
                highlights = self.repo.get_highlights_for_pages(
                    self.state.current_book_id, visible_pages
                )
                self.canvas_ctrl.draw_highlights(highlights)

                notes = self.repo.get_notes_for_pages(self.state.current_book_id, visible_pages)
                self.canvas_ctrl.draw_notes(notes)

            if self.state.book_search_term:
                rects_map: dict[int, list[tuple[float, float, float, float]]] = {
                    p: self.doc_service.search_rects_on_page(p, self.state.book_search_term)
                    for p in visible_pages
                }
                self.canvas_ctrl.draw_search_highlights(rects_map)

            if fast:
                self._refine_job = self.root.after(
                    PROGRESSIVE_REFINE_MS, lambda: self.show_page(fast=False)
                )
            else:
                self.doc_service.prefetch_neighbors(
                    self.state.page_num,
                    self.state.double_page_mode,
                    self.state.color_filter,
                )
        except Exception:
            logger.exception("Erro ao renderizar página %s", self.state.page_num)

    def _on_continuous_page_change(self, new_page: int, rel_in_slot: float) -> None:
        if new_page != self.state.page_num:
            self.state.page_num = new_page
            self.show_page(fast=True, align_continuous_to_current=False)
            self.canvas_ctrl.scroll_to_page_slot(self.state.page_num, rel_in_slot)

    def _on_text_copied(self, copied: str) -> None:
        if copied:
            self.root.clipboard_clear()
            self.root.clipboard_append(copied)
            self.status_bar.show_toast(f"✓ Texto copiado ({len(copied)} caracteres)")
        else:
            self.status_bar.show_toast("Nenhum texto selecionável nesta área")

    def _update_status_bar(self) -> None:
        if self.state.continuous_scroll_mode:
            layout = "Contínuo"
        else:
            pages = "2 Pág" if self.state.double_page_mode else "1 Pág"
            direction = "Oriental" if self.state.oriental_reading_mode else "Ocidental"
            layout = f"{pages} | {direction}"

        parts = [layout, self.state.fit_mode.label, self.state.color_filter.label]
        if self.doc_service.is_reflowable:
            parts.append(f"Fonte {self.doc_service.font_size}pt")
        if self.state.highlight_mode:
            parts.append(f"🖍️ {self.state.highlight_color.label}")
        summary = " | ".join(parts)

        self.btn_color_filter.config(text=f"🎨 Cor: {self.state.color_filter.label} (K)")
        hl_text = (
            f"🖍️ Destaque: {self.state.highlight_color.label} (H)"
            if self.state.highlight_mode
            else "🖍️ Destaque: OFF (H)"
        )
        self.btn_highlight_mode.config(
            text=hl_text,
            fg=self.state.highlight_color.hex_fill
            if self.state.highlight_mode
            else THEME.text_secondary,
        )

        is_bm = bool(
            self.doc_service.is_open
            and self.state.current_book_id
            and self.repo.is_bookmarked(self.state.current_book_id, self.state.page_num)
        )
        self.bookmark_button.config(fg=THEME.accent_highlight if is_bm else THEME.text_muted)

        total = self.doc_service.page_count if self.doc_service.is_open else 0
        self.status_bar.update_status(summary, self.state.zoom_scale, self.state.page_num, total)

    # -------------------------------------------------------------------------
    # Navegação de Páginas, Histórico (Alt+←/→), Zoom e Tipografia
    # -------------------------------------------------------------------------
    def _jump_to_page_index(self, page_index: int, record_history: bool = True) -> None:
        if not self.doc_service.is_open:
            return
        target = max(0, min(page_index, self.doc_service.page_count - 1))
        if record_history:
            self.state.record_jump(self.state.page_num, target)
        self.state.page_num = target
        self.show_page(fast=False, align_continuous_to_current=True)
        if not self.state.continuous_scroll_mode:
            self.canvas_ctrl.reset_scroll()

    def navigate_history_back(self) -> None:
        if not self.doc_service.is_open:
            return
        target = self.state.navigate_back()
        if target is not None:
            self._jump_to_page_index(target, record_history=False)
            self.status_bar.show_toast(f"↩ Voltou para pág. {target + 1}")

    def navigate_history_forward(self) -> None:
        if not self.doc_service.is_open:
            return
        target = self.state.navigate_forward()
        if target is not None:
            self._jump_to_page_index(target, record_history=False)
            self.status_bar.show_toast(f"↪ Avançou para pág. {target + 1}")

    def _on_jump_to_page_input(self, raw_value: str) -> None:
        if not self.doc_service.is_open:
            return
        try:
            target = int(raw_value) - 1
        except ValueError:
            messagebox.showerror("Entrada Inválida", "Digite apenas números inteiros.")
            return
        total = self.doc_service.page_count
        if 0 <= target < total:
            self._jump_to_page_index(target)
            self.canvas_ctrl.focus_canvas()
            self.status_bar.clear_page_input()
        else:
            messagebox.showwarning("Página Inválida", f"Informe um número entre 1 e {total}.")

    def first_page(self) -> None:
        self._jump_to_page_index(0)

    def last_page(self) -> None:
        if self.doc_service.is_open:
            self._jump_to_page_index(self.doc_service.page_count - 1)

    def next_page(self) -> None:
        if not self.doc_service.is_open:
            return
        step = 2 if (self.state.double_page_mode and not self.state.continuous_scroll_mode) else 1
        max_page = self.doc_service.page_count - 1
        if self.state.page_num < max_page:
            self.state.page_num = min(self.state.page_num + step, max_page)
            self.state.register_pages_turned(step)
            self.show_page(fast=True, align_continuous_to_current=True)
            if not self.state.continuous_scroll_mode:
                self.canvas_ctrl.reset_scroll()

    def prev_page(self) -> None:
        if not self.doc_service.is_open:
            return
        step = 2 if (self.state.double_page_mode and not self.state.continuous_scroll_mode) else 1
        if self.state.page_num > 0:
            self.state.page_num = max(0, self.state.page_num - step)
            self.show_page(fast=True, align_continuous_to_current=True)
            if not self.state.continuous_scroll_mode:
                self.canvas_ctrl.reset_scroll()

    def adjust_epub_font_size(self, delta: int) -> None:
        if not self.doc_service.is_open:
            return
        if not self.doc_service.is_reflowable:
            self.status_bar.show_toast("Ajuste de fonte disponível apenas em EPUB/MOBI")
            return
        if self.doc_service.set_font_size(self.doc_service.font_size + delta):
            self.state.epub_font_size = self.doc_service.font_size
            self.state.page_num = min(self.state.page_num, max(0, self.doc_service.page_count - 1))
            self._persist_current_book_preferences()
            self.show_page(fast=False, align_continuous_to_current=True)
            self.status_bar.show_toast(f"Fonte ajustada para {self.state.epub_font_size}pt")

    def _on_zoom(self, event: tk.Event) -> None:
        if not self.doc_service.is_open:
            return
        if event.delta > 0:
            self.state.zoom_scale *= ZOOM_STEP_FACTOR
        else:
            self.state.zoom_scale /= ZOOM_STEP_FACTOR
        self.state.zoom_scale = max(MIN_ZOOM, min(self.state.zoom_scale, MAX_ZOOM))
        self.show_page(fast=True)

    def reset_zoom(self) -> None:
        self.state.zoom_scale = 1.0
        self.show_page(fast=False, align_continuous_to_current=True)
        if not self.state.continuous_scroll_mode:
            self.canvas_ctrl.reset_scroll(reset_x=True)

    # -------------------------------------------------------------------------
    # Marca-Texto (Highlights) e Marcadores (Bookmarks)
    # -------------------------------------------------------------------------
    def toggle_highlight_mode(self) -> None:
        self.state.highlight_mode = not self.state.highlight_mode
        self._update_status_bar()
        msg = (
            f"🖍️ Marca-texto ATIVO ({self.state.highlight_color.label}) — use Shift+Arrastar"
            if self.state.highlight_mode
            else "Marca-texto desativado"
        )
        self.status_bar.show_toast(msg)

    def cycle_highlight_color(self) -> None:
        self.state.highlight_color = self.state.highlight_color.next_color()
        self.state.highlight_mode = True
        self._update_status_bar()
        self.status_bar.show_toast(f"🖍️ Cor do marca-texto: {self.state.highlight_color.label}")

    def _create_highlight(
        self, page_index: int, pdf_rect: tuple[float, float, float, float], text: str
    ) -> None:
        if not self.state.current_book_id:
            return
        self.repo.add_highlight(
            self.state.current_book_id,
            page_index,
            pdf_rect,
            self.state.highlight_color,
            text,
        )
        self._refresh_notes_sidebar()
        self.show_page(fast=False)
        self.status_bar.show_toast(f"✓ Destaque salvo ({self.state.highlight_color.label})")

    def _confirm_delete_highlight(self, hl: HighlightRecord) -> None:
        preview = (hl.text[:80] + "...") if len(hl.text) > 80 else (hl.text or "(sem texto)")
        if messagebox.askyesno(
            "Remover Destaque",
            f"Deseja remover este destaque ({hl.color.label})?\n\n{preview}",
        ):
            self.repo.delete_highlight(hl.highlight_id)
            self._refresh_notes_sidebar()
            self.show_page(fast=False)
            self.status_bar.show_toast("Destaque removido")

    def toggle_bookmark_current_page(self) -> None:
        if not self.doc_service.is_open or not self.state.current_book_id:
            return
        chapter = resolve_chapter_for_page(self.state.page_num, self.doc_service.get_toc())
        added = self.repo.toggle_bookmark(
            self.state.current_book_id, self.state.page_num, label=chapter
        )
        self._refresh_bookmarks_sidebar()
        self._update_status_bar()
        self.status_bar.show_toast(
            f"🔖 Página {self.state.page_num + 1} marcada"
            if added
            else f"Marcador removido da pág. {self.state.page_num + 1}"
        )

    def _refresh_bookmarks_sidebar(self) -> None:
        if not self.doc_service.is_open or not self.state.current_book_id:
            self.right_panel.set_bookmarks([])
            return
        self.right_panel.set_bookmarks(self.repo.get_bookmarks_for_book(self.state.current_book_id))

    # -------------------------------------------------------------------------
    # Busca Interna (Ctrl+F)
    # -------------------------------------------------------------------------
    def open_in_book_search(self) -> None:
        if not self.doc_service.is_open:
            return
        if not self.state.show_search_bar:
            self.state.show_search_bar = True
            self.in_book_search_bar.pack(side=tk.TOP, fill=tk.X, before=self.content_layout)
        self.in_book_search_bar.focus_input()

    def close_in_book_search(self) -> None:
        if self.state.show_search_bar:
            self.state.show_search_bar = False
            self.in_book_search_bar.pack_forget()
        self.state.reset_book_search()
        self.in_book_search_bar.set_status("")
        self.canvas_ctrl.clear_search_highlights()
        self.canvas_ctrl.focus_canvas()

    def execute_in_book_search(self, term: str) -> None:
        cleaned = term.strip()
        if not cleaned or not self.doc_service.is_open:
            self.state.reset_book_search()
            self.in_book_search_bar.set_status("")
            self.canvas_ctrl.clear_search_highlights()
            return

        self.state.book_search_term = cleaned
        self.state.book_search_pages = self.doc_service.search_all_pages(cleaned)
        if not self.state.book_search_pages:
            self.state.book_search_cursor = -1
            self.in_book_search_bar.set_status("0 páginas encontradas")
            self.canvas_ctrl.clear_search_highlights()
            return

        next_idx = next(
            (i for i, p in enumerate(self.state.book_search_pages) if p >= self.state.page_num),
            0,
        )
        self.state.book_search_cursor = next_idx
        self._jump_to_search_cursor()

    def next_search_match(self) -> None:
        if not self.state.book_search_pages:
            return
        self.state.book_search_cursor = (self.state.book_search_cursor + 1) % len(
            self.state.book_search_pages
        )
        self._jump_to_search_cursor()

    def prev_search_match(self) -> None:
        if not self.state.book_search_pages:
            return
        self.state.book_search_cursor = (self.state.book_search_cursor - 1) % len(
            self.state.book_search_pages
        )
        self._jump_to_search_cursor()

    def _jump_to_search_cursor(self) -> None:
        target = self.state.book_search_pages[self.state.book_search_cursor]
        self.in_book_search_bar.set_status(
            f"Ocorrência {self.state.book_search_cursor + 1} / "
            f"{len(self.state.book_search_pages)} (Pág {target + 1})"
        )
        self._jump_to_page_index(target)

    # -------------------------------------------------------------------------
    # Modos, Menu, Tela Cheia e Painel Direito
    # -------------------------------------------------------------------------
    def toggle_favorite(self) -> None:
        if not self.doc_service.is_open or not self.state.current_book_id:
            return
        is_fav = self.repo.toggle_favorite(self.state.current_book_id)
        self.fav_button.config(text="★" if is_fav else "☆")
        self.refresh_tree()

    def toggle_night_filter(self) -> None:
        self.state.color_filter = (
            ColorFilter.NORMAL
            if self.state.color_filter == ColorFilter.NIGHT
            else ColorFilter.NIGHT
        )
        self._persist_and_refresh_view()

    def cycle_color_filter(self) -> None:
        self.state.color_filter = self.state.color_filter.next_filter()
        self._persist_and_refresh_view()

    def toggle_continuous_mode(self) -> None:
        self.state.continuous_scroll_mode = not self.state.continuous_scroll_mode
        if self.state.continuous_scroll_mode:
            self.state.double_page_mode = False
        self._persist_and_refresh_view(align_continuous=True)

    def toggle_page_mode(self) -> None:
        self.state.double_page_mode = not self.state.double_page_mode
        if self.state.double_page_mode:
            self.state.continuous_scroll_mode = False
        self._persist_and_refresh_view()

    def toggle_reading_direction(self) -> None:
        self.state.oriental_reading_mode = not self.state.oriental_reading_mode
        self._persist_and_refresh_view()

    def toggle_fit_mode(self) -> None:
        self.state.fit_mode = self.state.fit_mode.toggled()
        self.state.zoom_scale = 1.0
        self._persist_and_refresh_view(align_continuous=True)
        if self.doc_service.is_open and not self.state.continuous_scroll_mode:
            self.canvas_ctrl.reset_scroll(reset_x=True)

    def _persist_and_refresh_view(self, align_continuous: bool = False) -> None:
        self._persist_current_book_preferences()
        if self.doc_service.is_open:
            self.show_page(fast=False, align_continuous_to_current=align_continuous)
        else:
            self._update_status_bar()

    def show_shortcuts_dialog(self) -> None:
        if self._shortcuts_dialog is not None and self._shortcuts_dialog.winfo_exists():
            self._shortcuts_dialog.lift()
            self._shortcuts_dialog.focus_set()
            return
        self._shortcuts_dialog = ShortcutsDialog(self.root)

    def show_settings_menu(self) -> None:
        menu = tk.Menu(
            self.root,
            tearoff=0,
            bg=THEME.bg_surface,
            fg=THEME.text_primary,
            activebackground=THEME.accent,
        )
        menu.add_command(
            label="📝 Notas e Destaques (N)", command=lambda: self.toggle_right_panel("notes")
        )
        menu.add_command(
            label="📑 Sumário / Capítulos (T)", command=lambda: self.toggle_right_panel("toc")
        )
        menu.add_command(
            label="🔖 Marcadores (B)", command=lambda: self.toggle_right_panel("bookmarks")
        )
        menu.add_command(label="🖼️ Estante Visual de Capas (G)", command=self.toggle_shelf_view)
        menu.add_command(label="📊 Estatísticas de Leitura (S)", command=self.show_stats_dialog)
        menu.add_separator()
        menu.add_command(
            label=f"🖍️ Marca-Texto: {'ATIVO' if self.state.highlight_mode else 'OFF'} (H)",
            command=self.toggle_highlight_mode,
        )
        menu.add_command(
            label=f"🎨 Cor do Marca-Texto: {self.state.highlight_color.label} (Shift+H)",
            command=self.cycle_highlight_color,
        )
        menu.add_separator()
        menu.add_command(
            label="📜 Leitura Contínua: ATIVA (V)"
            if self.state.continuous_scroll_mode
            else "📜 Leitura Contínua: OFF (V)",
            command=self.toggle_continuous_mode,
        )
        menu.add_command(
            label="📖 Modo: 2 Páginas (+)"
            if self.state.double_page_mode
            else "📖 Modo: 1 Página (+)",
            command=self.toggle_page_mode,
        )
        menu.add_command(
            label="⇄ Sentido: Oriental (=)"
            if self.state.oriental_reading_mode
            else "⇄ Sentido: Ocidental (=)",
            command=self.toggle_reading_direction,
        )
        menu.add_command(
            label=f"↔️ Ajuste: {self.state.fit_mode.label} (W)",
            command=self.toggle_fit_mode,
        )
        menu.add_command(
            label=f"🎨 Filtro de Cor: {self.state.color_filter.label} (K)",
            command=self.cycle_color_filter,
        )
        if self.doc_service.is_reflowable:
            menu.add_separator()
            menu.add_command(
                label=f"🔤 Aumentar Fonte EPUB ({self.doc_service.font_size}pt)  ]",
                command=lambda: self.adjust_epub_font_size(EPUB_FONT_STEP),
            )
            menu.add_command(
                label=f"🔤 Diminuir Fonte EPUB ({self.doc_service.font_size}pt)  [",
                command=lambda: self.adjust_epub_font_size(-EPUB_FONT_STEP),
            )
        menu.add_separator()
        menu.add_command(
            label="💾 Salvar Preferências para Categoria Atual",
            command=self.save_preferences_for_current_category,
        )
        menu.add_command(label="🔍 Resetar Zoom (0)", command=self.reset_zoom)
        menu.add_separator()
        menu.add_command(
            label="💾 Exportar Backup Completo (.json)", command=self.export_backup_json
        )
        menu.add_command(label="📂 Restaurar Backup (.json)", command=self.import_backup_json)
        menu.add_separator()
        menu.add_command(label="⌨️ Todos os Comandos (F1)", command=self.show_shortcuts_dialog)

        try:
            x = self.btn_menu.winfo_rootx()
            y = self.btn_menu.winfo_rooty() + self.btn_menu.winfo_height()
            menu.post(x, y)
        except tk.TclError:
            menu.post(self.root.winfo_pointerx(), self.root.winfo_pointery())

    def toggle_fullscreen(self) -> None:
        self.state.is_fullscreen = not self.state.is_fullscreen
        self.root.attributes("-fullscreen", self.state.is_fullscreen)
        if self.state.is_fullscreen:
            for widget in (self.sidebar, self.top_bar, self.status_bar):
                widget.pack_forget()
        else:
            self.sidebar.pack(side=tk.LEFT, fill=tk.Y)
            self.top_bar.pack(side=tk.TOP, fill=tk.X, before=self.content_layout)
            self.content_layout.pack(expand=True, fill=tk.BOTH)
            self.status_bar.pack(side=tk.BOTTOM, fill=tk.X)
        self.root.after(100, lambda: self.show_page(fast=False))

    def toggle_right_panel(self, tab: str) -> None:
        if self.state.show_right_panel and self.state.right_panel_tab == tab:
            self.state.show_right_panel = False
            self.right_panel.pack_forget()
            if self.doc_service.is_open:
                self.show_page(fast=False)
            return
        self.open_right_panel(tab)

    def open_right_panel(self, tab: str) -> None:
        self.state.right_panel_tab = tab
        if not self.state.show_right_panel:
            self.state.show_right_panel = True
            self.right_panel.pack(side=tk.RIGHT, fill=tk.Y)
        self.right_panel.show_tab(tab)
        if tab == "notes":
            self._refresh_notes_sidebar()
        elif tab == "toc":
            self.right_panel.set_toc(self.doc_service.get_toc())
        else:
            self._refresh_bookmarks_sidebar()
        if self.doc_service.is_open:
            self.show_page(fast=False)

    # -------------------------------------------------------------------------
    # Anotações e Exportação Obsidian / TXT
    # -------------------------------------------------------------------------
    def _open_create_note_dialog(self, page_index: int, rel_x: float, rel_y: float) -> None:
        NoteEditorDialog(
            self.root,
            is_edit=False,
            on_save=lambda text: self._create_note(page_index, rel_x, rel_y, text),
        )

    def _create_note(self, page_index: int, rel_x: float, rel_y: float, content: str) -> None:
        self.repo.add_note(self.state.current_book_id, page_index, rel_x, rel_y, content)
        self._refresh_notes_sidebar()
        self.show_page(fast=False)

    def _open_edit_note_dialog(self, note: NoteRecord) -> None:
        NoteEditorDialog(
            self.root,
            initial_text=note.content,
            is_edit=True,
            on_save=lambda text: self._save_edited_note(note.note_id, text),
            on_delete=lambda: self._remove_note(note.note_id),
        )

    def _save_edited_note(self, note_id: int, content: str) -> None:
        self.repo.update_note(note_id, content)
        self._refresh_notes_sidebar()
        self.show_page(fast=False)

    def _remove_note(self, note_id: int) -> None:
        self.repo.delete_note(note_id)
        self._refresh_notes_sidebar()
        self.show_page(fast=False)

    def _refresh_notes_sidebar(self) -> None:
        if not self.doc_service.is_open or not self.state.current_book_id:
            self.right_panel.set_notes([], [])
            return
        self.right_panel.set_notes(
            self.repo.get_all_notes_for_book(self.state.current_book_id),
            self.repo.get_all_highlights_for_book(self.state.current_book_id),
        )

    def export_notes(self) -> None:
        if not self.doc_service.is_open or not self.state.current_book_id:
            messagebox.showinfo("Exportar Notas", "Abra um livro primeiro.")
            return
        notes = self.repo.get_all_notes_for_book(self.state.current_book_id)
        highlights = self.repo.get_all_highlights_for_book(self.state.current_book_id)
        if not notes and not highlights:
            messagebox.showinfo("Exportar Notas", "Este livro ainda não possui notas ou destaques.")
            return
        book_name = os.path.splitext(os.path.basename(self.doc_service.file_path))[0]
        save_path = filedialog.asksaveasfilename(
            title="Exportar Notas e Destaques (Obsidian / TXT)",
            initialfile=f"notas_{book_name}.md",
            defaultextension=".md",
            filetypes=[("Markdown / Obsidian", "*.md"), ("Texto Simples", "*.txt")],
        )
        if not save_path:
            return
        fmt = "txt" if save_path.lower().endswith(".txt") else "md"
        prog = self.repo.get_progress_record(self.state.current_book_id)
        content = format_notes_export(
            book_name,
            notes,
            self.doc_service.get_toc(),
            fmt=fmt,
            highlights=highlights,
            progress_percent=prog.percent if prog else None,
        )
        try:
            with open(save_path, "w", encoding="utf-8") as handle:
                handle.write(content)
            self.status_bar.show_toast("✓ Notas e destaques exportados!")
        except OSError as exc:
            logger.exception("Erro ao exportar notas para %s", save_path)
            messagebox.showerror("Erro ao Exportar", f"Não foi possível salvar:\n{exc}")

    # -------------------------------------------------------------------------
    # Bloco 3: Estante Visual, Estatísticas de Leitura e Backup JSON
    # -------------------------------------------------------------------------
    def _flush_reading_session(self) -> None:
        session_data = self.state.finish_reading_session()
        if session_data is None or not self.state.current_book_id:
            return
        started_at, ended_at, duration_s, pages_read = session_data
        if duration_s >= MIN_SESSION_SECONDS or pages_read > 0:
            self.repo.record_reading_session(
                self.state.current_book_id,
                started_at,
                ended_at,
                duration_s,
                pages_read,
            )

    def toggle_shelf_view(self) -> None:
        if self.state.shelf_view_active:
            self.close_shelf_view()
        else:
            self.open_shelf_view()

    def open_shelf_view(self) -> None:
        self.state.shelf_view_active = True
        self.canvas_ctrl.pack_forget()
        self.shelf_view.pack(side=tk.LEFT, expand=True, fill=tk.BOTH)
        self.shelf_view.load_books(self._last_scanned_nodes)

    def close_shelf_view(self) -> None:
        if not self.state.shelf_view_active:
            return
        self.state.shelf_view_active = False
        self.shelf_view.pack_forget()
        self.canvas_ctrl.pack(side=tk.LEFT, expand=True, fill=tk.BOTH)
        if self.doc_service.is_open:
            self.show_page(fast=False)

    def _open_book_from_shelf(self, path: str) -> None:
        self.close_shelf_view()
        self.open_book(path)

    def show_stats_dialog(self) -> None:
        # Atualiza sessão em andamento sem encerrar a leitura
        if self.doc_service.is_open and self.state.current_book_id:
            self._flush_reading_session()
            self.state.start_reading_session()
            book_stats = self.repo.get_book_stats(self.state.current_book_id)
            book_title = os.path.basename(self.doc_service.file_path)
        else:
            book_stats = None
            book_title = ""

        global_stats = self.repo.get_global_stats()
        ReadingStatsDialog(
            self.root,
            global_stats=global_stats,
            book_title=book_title,
            book_stats=book_stats,
        )

    def export_backup_json(self) -> None:
        save_path = filedialog.asksaveasfilename(
            title="Exportar Backup Completo do Library Reader",
            initialfile="library_reader_backup.json",
            defaultextension=".json",
            filetypes=[("JSON Backup", "*.json")],
        )
        if not save_path:
            return
        try:
            export_backup_file(self.repo, save_path)
            self.status_bar.show_toast("✓ Backup JSON exportado com sucesso!")
        except OSError as exc:
            logger.exception("Erro ao exportar backup JSON para %s", save_path)
            messagebox.showerror("Erro no Backup", f"Não foi possível salvar:\n{exc}")

    def import_backup_json(self) -> None:
        open_path = filedialog.askopenfilename(
            title="Selecionar Backup JSON do Library Reader",
            filetypes=[("JSON Backup", "*.json")],
        )
        if not open_path:
            return
        replace = messagebox.askyesno(
            "Modo de Restauração",
            "Deseja SUBSTITUIR os dados atuais pelo backup?\n\n"
            "• Sim = Substitui tudo\n• Não = Mescla com os dados atuais",
        )
        try:
            counts = import_backup_file(self.repo, open_path, replace=replace)
            total_imported = sum(counts.values())
            self._refresh_recent_books_ui()
            self.refresh_tree()
            if self.doc_service.is_open:
                self._refresh_notes_sidebar()
                self._refresh_bookmarks_sidebar()
                self.show_page(fast=False)
            self.status_bar.show_toast(f"✓ Backup restaurado ({total_imported} registros)")
        except Exception as exc:
            logger.exception("Erro ao restaurar backup JSON de %s", open_path)
            messagebox.showerror("Erro na Restauração", f"Falha ao importar backup:\n{exc}")
