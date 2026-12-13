"""Ponto de entrada e controlador principal da interface do Library Reader."""

import os
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Dict, List, Optional, Tuple

from PIL import ImageTk

from config import (
    APP_TITLE,
    ColorFilter,
    DEFAULT_WINDOW_GEOMETRY,
    FitMode,
    LibraryFilter,
    MAX_ZOOM,
    MIN_ZOOM,
    PROGRESSIVE_REFINE_MS,
    RESIZE_DEBOUNCE_MS,
    SEARCH_DEBOUNCE_MS,
    THEME,
    ZOOM_STEP_FACTOR,
    get_db_path,
)
from database import (
    LibraryRepository,
    NoteRecord,
    ReadingPreferences,
    RecentBookRecord,
)
from document_service import DocumentService, PageSlot, RenderMetrics, TocEntry
from library_scanner import LibraryScanner, TreeNodeData
from notes_exporter import format_notes_export
from ui_components import InBookSearchBar, NoteEditorDialog, ShortcutsDialog, Tooltip


class LibraryReaderApp:
    """Controlador principal da aplicação de leitura."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry(DEFAULT_WINDOW_GEOMETRY)

        # Serviços e Repositórios
        self.repo = LibraryRepository(get_db_path())
        self.doc_service = DocumentService()
        self.scanner = LibraryScanner()

        # Estado da Aplicação
        self.base_path: str = ""
        self.current_book_id: str = ""
        self.page_num: int = 0
        self.zoom_scale: float = 1.0
        self.fit_mode: FitMode = FitMode.FIT_PAGE
        self.color_filter: ColorFilter = ColorFilter.NORMAL
        self.double_page_mode: bool = False
        self.oriental_reading_mode: bool = False
        self.continuous_scroll_mode: bool = False
        self.library_filter: LibraryFilter = LibraryFilter.ALL
        self.is_fullscreen: bool = False

        # Estado de Painéis e Busca Interna
        self.show_right_panel: bool = False
        self.right_panel_tab: str = "notes"  # "notes" ou "toc"
        self.show_search_bar: bool = False
        self._book_search_term: str = ""
        self._book_search_pages: List[int] = []
        self._book_search_cursor: int = -1

        # Estado interno de renderização, eventos, seleção de texto e threads
        self._photo: Optional[ImageTk.PhotoImage] = None
        self._last_metrics: Optional[RenderMetrics] = None
        self._search_job: Optional[str] = None
        self._resize_job: Optional[str] = None
        self._refine_job: Optional[str] = None
        self._toast_job: Optional[str] = None
        self._last_canvas_size: Tuple[int, int] = (0, 0)
        self._scan_request_id: int = 0
        self._opened_folders_stack: List[str] = []
        self._closed_folders_stack: List[str] = []
        self._notes_index_map: List[int] = []
        self._toc_entries: List[TocEntry] = []
        self._recent_books: List[RecentBookRecord] = []
        self._shortcuts_dialog: Optional[ShortcutsDialog] = None
        self._drag_origin: Dict[str, int] = {"x": 0, "y": 0}
        self._sel_origin: Optional[Tuple[float, float]] = None
        self._sel_rect_id: Optional[int] = None

        self._setup_styles()
        self._setup_ui()
        self._setup_bindings()

        self.root.update_idletasks()
        self._restore_last_session()

    # =========================================================================
    # Configuração de Estilos e Interface
    # =========================================================================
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
        self._build_sidebar()
        self._build_main_area()

    def _build_sidebar(self) -> None:
        self.side_frame = tk.Frame(
            self.root, width=290, bg=THEME.bg_side, padx=14, pady=10
        )
        self.side_frame.pack(side=tk.LEFT, fill=tk.Y)
        self.side_frame.pack_propagate(False)

        tk.Button(
            self.side_frame,
            text="📁 Selecionar Biblioteca",
            command=self.select_library,
            bg=THEME.accent,
            fg=THEME.text_primary,
            relief="flat",
            font=("Segoe UI", 9, "bold"),
            pady=8,
            cursor="hand2",
        ).pack(pady=(6, 6), fill=tk.X)

        # Seção "Continuar Lendo" (Histórico Recente)
        tk.Label(
            self.side_frame,
            text="⏱️ CONTINUAR LENDO",
            bg=THEME.bg_side,
            fg=THEME.text_muted,
            font=("Segoe UI", 7, "bold"),
        ).pack(pady=(6, 2), anchor="w")

        self.recent_list = tk.Listbox(
            self.side_frame,
            height=4,
            bg=THEME.bg_input,
            fg=THEME.text_secondary,
            selectbackground=THEME.accent_highlight,
            selectforeground=THEME.text_primary,
            borderwidth=0,
            highlightthickness=0,
            font=("Segoe UI", 8),
        )
        self.recent_list.pack(fill=tk.X, pady=(0, 8))
        self.recent_list.bind("<<ListboxSelect>>", self._on_recent_selected)

        tk.Label(
            self.side_frame,
            text="CATEGORIA",
            bg=THEME.bg_side,
            fg=THEME.text_muted,
            font=("Segoe UI", 7, "bold"),
        ).pack(pady=(4, 0), anchor="w")

        self.cat_filter = ttk.Combobox(self.side_frame, state="readonly")
        self.cat_filter.pack(pady=4, fill=tk.X)
        self.cat_filter.bind("<<ComboboxSelected>>", lambda _e: self.refresh_tree())

        tk.Label(
            self.side_frame,
            text="FILTRAR BIBLIOTECA",
            bg=THEME.bg_side,
            fg=THEME.text_muted,
            font=("Segoe UI", 7, "bold"),
        ).pack(pady=(10, 0), anchor="w")

        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", self._on_library_filter_change)
        self.search_entry = tk.Entry(
            self.side_frame,
            textvariable=self.search_var,
            bg=THEME.bg_input,
            fg=THEME.text_primary,
            borderwidth=0,
            insertbackground=THEME.text_primary,
        )
        self.search_entry.pack(fill=tk.X, pady=4, ipady=3)

        self.search_count_label = tk.Label(
            self.side_frame,
            text="0 títulos",
            bg=THEME.bg_side,
            fg="#666666",
            font=("Segoe UI", 8, "italic"),
        )
        self.search_count_label.pack(anchor="w")

        self._build_library_tree()

        self.btn_status_filter = tk.Button(
            self.side_frame,
            text=self.library_filter.button_label,
            command=self.cycle_library_filter,
            bg="#333333",
            fg=THEME.text_primary,
            relief="flat",
            font=("Segoe UI", 9, "bold"),
            pady=7,
            cursor="hand2",
        )
        self.btn_status_filter.pack(pady=4, fill=tk.X)

        tk.Button(
            self.side_frame,
            text="❌ Fechar Livro",
            command=self.close_book,
            bg=THEME.danger,
            fg=THEME.text_primary,
            relief="flat",
            font=("Segoe UI", 9, "bold"),
            pady=7,
            cursor="hand2",
        ).pack(pady=4, fill=tk.X)

    def _build_library_tree(self) -> None:
        tree_frame = tk.Frame(self.side_frame, bg=THEME.bg_side)
        tree_frame.pack(expand=True, fill=tk.BOTH, pady=8)

        v_scroll = tk.Scrollbar(tree_frame, orient=tk.VERTICAL)
        h_scroll = tk.Scrollbar(tree_frame, orient=tk.HORIZONTAL)

        self.tree = ttk.Treeview(
            tree_frame,
            columns=("path",),
            show="tree",
            selectmode="browse",
            yscrollcommand=v_scroll.set,
            xscrollcommand=h_scroll.set,
        )
        self.tree.column("#0", width=600, minwidth=1000, stretch=tk.NO)
        self.tree.column("path", width=0, stretch=tk.NO)

        v_scroll.config(command=self.tree.yview)
        h_scroll.config(command=self.tree.xview)

        self.tree.grid(row=0, column=0, sticky="nsew")
        v_scroll.grid(row=0, column=1, sticky="ns")
        h_scroll.grid(row=1, column=0, sticky="ew")

        tree_frame.grid_columnconfigure(0, weight=1)
        tree_frame.grid_rowconfigure(0, weight=1)

    def _build_main_area(self) -> None:
        self.main_frame = tk.Frame(self.root, bg=THEME.bg_main)
        self.main_frame.pack(side=tk.RIGHT, expand=True, fill=tk.BOTH)

        # Barra Superior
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
        self.fav_button.pack(side=tk.RIGHT, padx=20)

        # Barra de Busca Interna no Livro (oculta por padrão)
        self.in_book_search_bar = InBookSearchBar(
            self.main_frame,
            on_search=self.execute_in_book_search,
            on_prev=self.prev_search_match,
            on_next=self.next_search_match,
            on_close=self.close_in_book_search,
        )

        # Layout Central (Canvas + Painel Direito de Notas/Sumário)
        self.content_layout = tk.Frame(self.main_frame, bg=THEME.bg_main)
        self.content_layout.pack(expand=True, fill=tk.BOTH)

        canvas_container = tk.Frame(self.content_layout, bg=THEME.bg_main)
        canvas_container.pack(side=tk.LEFT, expand=True, fill=tk.BOTH)

        self.v_canvas_scroll = tk.Scrollbar(canvas_container, orient=tk.VERTICAL)
        self.h_canvas_scroll = tk.Scrollbar(canvas_container, orient=tk.HORIZONTAL)
        self.canvas = tk.Canvas(
            canvas_container,
            bg=THEME.bg_main,
            highlightthickness=0,
            yscrollcommand=self._on_canvas_yscroll,
            xscrollcommand=self.h_canvas_scroll.set,
        )
        self.v_canvas_scroll.config(command=self.canvas.yview)
        self.h_canvas_scroll.config(command=self.canvas.xview)

        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.v_canvas_scroll.grid(row=0, column=1, sticky="ns")
        self.h_canvas_scroll.grid(row=1, column=0, sticky="ew")
        canvas_container.grid_columnconfigure(0, weight=1)
        canvas_container.grid_rowconfigure(0, weight=1)

        self._build_right_panel()
        self._build_footer_status_bar()

    def _build_right_panel(self) -> None:
        self.right_sidebar = tk.Frame(
            self.content_layout, bg=THEME.bg_side, width=275
        )
        self.right_sidebar.pack_propagate(False)

        tab_bar = tk.Frame(self.right_sidebar, bg=THEME.bg_side)
        tab_bar.pack(fill=tk.X, padx=8, pady=(8, 4))

        self.btn_tab_notes = tk.Button(
            tab_bar,
            text="📝 Notas",
            command=lambda: self.open_right_panel("notes"),
            bg=THEME.accent,
            fg=THEME.text_primary,
            relief="flat",
            font=("Segoe UI", 8, "bold"),
            pady=5,
            cursor="hand2",
        )
        self.btn_tab_notes.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(0, 2))

        self.btn_tab_toc = tk.Button(
            tab_bar,
            text="📑 Sumário",
            command=lambda: self.open_right_panel("toc"),
            bg=THEME.bg_surface,
            fg=THEME.text_secondary,
            relief="flat",
            font=("Segoe UI", 8, "bold"),
            pady=5,
            cursor="hand2",
        )
        self.btn_tab_toc.pack(side=tk.RIGHT, expand=True, fill=tk.X, padx=(2, 0))

        # Container de Notas + Botão de Exportação
        self.notes_panel_frame = tk.Frame(self.right_sidebar, bg=THEME.bg_side)
        self.notes_list = tk.Listbox(
            self.notes_panel_frame,
            bg=THEME.bg_input,
            fg=THEME.text_primary,
            borderwidth=0,
            highlightthickness=0,
            font=("Segoe UI", 9),
        )
        self.notes_list.pack(expand=True, fill=tk.BOTH, padx=8, pady=(8, 6))
        self.notes_list.bind("<<ListboxSelect>>", self._on_note_selected)

        tk.Button(
            self.notes_panel_frame,
            text="💾 Exportar Notas (.md / .txt)",
            command=self.export_notes,
            bg=THEME.accent_highlight,
            fg=THEME.text_primary,
            relief="flat",
            font=("Segoe UI", 8, "bold"),
            pady=6,
            cursor="hand2",
        ).pack(fill=tk.X, padx=8, pady=(0, 8))

        # Container de Sumário (TOC)
        self.toc_panel_frame = tk.Frame(self.right_sidebar, bg=THEME.bg_side)
        self.toc_list = tk.Listbox(
            self.toc_panel_frame,
            bg=THEME.bg_input,
            fg=THEME.text_primary,
            borderwidth=0,
            highlightthickness=0,
            font=("Segoe UI", 9),
        )
        self.toc_list.pack(expand=True, fill=tk.BOTH, padx=8, pady=8)
        self.toc_list.bind("<<ListboxSelect>>", self._on_toc_selected)

    def _build_footer_status_bar(self) -> None:
        self.progress_frame = tk.Frame(self.main_frame, bg=THEME.bg_main, height=34)
        self.progress_frame.pack(side=tk.BOTTOM, fill=tk.X)

        self.progress_bar = ttk.Progressbar(
            self.progress_frame,
            orient=tk.HORIZONTAL,
            mode="determinate",
            style="TProgressbar",
        )
        self.progress_bar.pack(side=tk.TOP, fill=tk.X)

        bar_row = tk.Frame(self.progress_frame, bg=THEME.bg_main)
        bar_row.pack(fill=tk.X, padx=12, pady=4)

        tk.Label(
            bar_row,
            text="Ir para:",
            bg=THEME.bg_main,
            fg=THEME.text_muted,
            font=("Segoe UI", 8),
        ).pack(side=tk.LEFT, padx=(0, 4))

        self.page_input = tk.Entry(
            bar_row,
            width=5,
            bg=THEME.bg_input,
            fg=THEME.text_primary,
            borderwidth=0,
            insertbackground=THEME.text_primary,
            justify="center",
        )
        self.page_input.pack(side=tk.LEFT)
        self.page_input.bind("<Return>", self._on_jump_to_page)

        self.mode_status_label = tk.Label(
            bar_row,
            text="1 Pág | Ocidental | Ajustar Página | Normal",
            bg=THEME.bg_main,
            fg=THEME.text_muted,
            font=("Segoe UI", 8),
        )
        self.mode_status_label.pack(side=tk.LEFT, padx=16)

        self.toast_label = tk.Label(
            bar_row,
            text="",
            bg=THEME.bg_main,
            fg=THEME.success,
            font=("Segoe UI", 8, "bold"),
        )
        self.toast_label.pack(side=tk.LEFT, padx=8)

        self.page_label = tk.Label(
            bar_row,
            text="0 / 0 (0.0%)",
            bg=THEME.bg_main,
            fg=THEME.text_secondary,
            font=("Segoe UI", 9, "bold"),
        )
        self.page_label.pack(side=tk.RIGHT)

        self.zoom_label = tk.Label(
            bar_row,
            text="Zoom: 100%",
            bg=THEME.bg_main,
            fg=THEME.text_muted,
            font=("Segoe UI", 8),
        )
        self.zoom_label.pack(side=tk.RIGHT, padx=14)

    def _show_toast(self, message: str, duration_ms: int = 2500) -> None:
        if self._toast_job is not None:
            self.root.after_cancel(self._toast_job)
        self.toast_label.config(text=message)
        self._toast_job = self.root.after(
            duration_ms, lambda: self.toast_label.config(text="")
        )

    # =========================================================================
    # Atalhos e Eventos
    # =========================================================================
    def _is_typing_in_input(self) -> bool:
        focused = self.root.focus_get()
        return isinstance(focused, (tk.Entry, tk.Text, ttk.Combobox))

    def _guard_shortcut(self, callback):
        def handler(_event: tk.Event) -> None:
            if not self._is_typing_in_input():
                callback()

        return handler

    def _setup_bindings(self) -> None:
        self.root.bind("<Right>", self._guard_shortcut(self.next_page))
        self.root.bind("<Left>", self._guard_shortcut(self.prev_page))
        self.root.bind("<asterisk>", self._guard_shortcut(self.toggle_favorite))
        self.root.bind("<plus>", self._guard_shortcut(self.toggle_page_mode))
        self.root.bind("<equal>", self._guard_shortcut(self.toggle_reading_direction))
        self.root.bind("</>", self._guard_shortcut(self.close_book))
        self.root.bind("0", self._guard_shortcut(self.reset_zoom))
        self.root.bind("w", self._guard_shortcut(self.toggle_fit_mode))
        self.root.bind("v", self._guard_shortcut(self.toggle_continuous_mode))
        self.root.bind("i", self._guard_shortcut(self.toggle_night_filter))
        self.root.bind("k", self._guard_shortcut(self.cycle_color_filter))
        self.root.bind("t", self._guard_shortcut(lambda: self.toggle_right_panel("toc")))
        self.root.bind("n", self._guard_shortcut(lambda: self.toggle_right_panel("notes")))
        self.root.bind("?", self._guard_shortcut(self.show_shortcuts_dialog))
        self.root.bind("<BackSpace>", self._guard_shortcut(self.close_last_folder))
        self.root.bind("<Shift-BackSpace>", self._guard_shortcut(self.reopen_last_folder))

        self.root.bind("<F1>", lambda _e: self.show_shortcuts_dialog())
        self.root.bind("<Control-f>", lambda _e: self.open_in_book_search())
        self.root.bind("<Control-F>", lambda _e: self.open_in_book_search())
        self.root.bind("<F11>", lambda _e: self.toggle_fullscreen())
        self.root.bind("<Escape>", self._on_escape_pressed)
        self.root.bind("<Control-Right>", lambda _e: self.next_file())
        self.root.bind("<Control-Left>", lambda _e: self.prev_file())
        self.root.bind("<Control-MouseWheel>", self._on_zoom)

        self.tree.bind("<<TreeviewSelect>>", self._on_tree_select)
        self.tree.bind("<<TreeviewOpen>>", self._on_folder_open)

        self.canvas.bind("<Configure>", self._on_canvas_configure)
        self.canvas.bind_all("<MouseWheel>", self._on_mousewheel)
        self.canvas.bind("<Button-3>", self._on_right_click_canvas)

        # Pan normal com botão esquerdo
        self.canvas.bind("<ButtonPress-1>", self._on_drag_start)
        self.canvas.bind("<B1-Motion>", self._on_drag_motion)
        self.canvas.bind("<ButtonRelease-1>", lambda _e: self.canvas.config(cursor="hand2"))

        # Seleção de texto com Shift + Botão Esquerdo
        self.canvas.bind("<Shift-ButtonPress-1>", self._on_text_select_start)
        self.canvas.bind("<Shift-B1-Motion>", self._on_text_select_motion)
        self.canvas.bind("<Shift-ButtonRelease-1>", self._on_text_select_end)

        self.canvas.bind("<Enter>", lambda _e: self.canvas.config(cursor="hand2"))

        self.tooltip = Tooltip(self.tree)
        self.tree.bind("<Motion>", self._on_tree_mouse_move)
        self.tree.bind("<Leave>", lambda _e: self.tooltip.hide())

        self.root.protocol("WM_DELETE_WINDOW", self.on_exit)

    def _on_escape_pressed(self, _event: tk.Event) -> None:
        if self.show_search_bar:
            self.close_in_book_search()
        elif self.is_fullscreen:
            self.exit_fullscreen()

    def _on_canvas_configure(self, event: tk.Event) -> None:
        new_size = (event.width, event.height)
        if (
            abs(new_size[0] - self._last_canvas_size[0]) <= 2
            and abs(new_size[1] - self._last_canvas_size[1]) <= 2
        ):
            return
        self._last_canvas_size = new_size

        if not self.doc_service.is_open:
            return
        if self._resize_job is not None:
            self.root.after_cancel(self._resize_job)
        self._resize_job = self.root.after(
            RESIZE_DEBOUNCE_MS, lambda: self.show_page(fast=False)
        )

    def on_exit(self) -> None:
        self.close_book()
        self.doc_service.shutdown()
        self.repo.close()
        self.root.destroy()

    # =========================================================================
    # Gestão da Biblioteca, Recentes e Filtros
    # =========================================================================
    def _restore_last_session(self) -> None:
        self._refresh_recent_books_ui()
        last_lib = self.repo.get_setting("last_library")
        if last_lib and os.path.isdir(last_lib):
            self.base_path = last_lib
            self._update_categories()
            self.refresh_tree()

        last_book = self.repo.get_setting("last_book")
        if last_book and os.path.exists(last_book):
            self.open_book(last_book)

    def _refresh_recent_books_ui(self) -> None:
        self.recent_list.delete(0, tk.END)
        self._recent_books = [
            rec for rec in self.repo.get_recent_books(limit=5) if os.path.exists(rec.last_abs_path)
        ]
        if not self._recent_books:
            self.recent_list.insert(tk.END, "(Nenhum livro recente)")
            return
        for rec in self._recent_books:
            prog = self.repo.get_progress_record(rec.book_id)
            suffix = ""
            if prog and prog.is_completed:
                suffix = " ✓"
            elif prog and prog.total_pages > 0:
                suffix = f" [{prog.percent}%]"
            self.recent_list.insert(tk.END, f"{rec.title}{suffix}")

    def _on_recent_selected(self, _event: tk.Event) -> None:
        selection = self.recent_list.curselection()
        if not selection or not self._recent_books:
            return
        idx = selection[0]
        if idx < len(self._recent_books):
            self.open_book(self._recent_books[idx].last_abs_path)
            self.canvas.focus_set()

    def select_library(self) -> None:
        selected_dir = filedialog.askdirectory()
        if not selected_dir:
            return
        self.base_path = selected_dir
        self.repo.set_setting("last_library", selected_dir)
        self._update_categories()
        self.refresh_tree()

    def _update_categories(self) -> None:
        categories = self.scanner.list_categories(self.base_path)
        self.cat_filter["values"] = categories
        self.cat_filter.current(0)

    def cycle_library_filter(self) -> None:
        order = [
            LibraryFilter.ALL,
            LibraryFilter.IN_PROGRESS,
            LibraryFilter.COMPLETED,
            LibraryFilter.FAVORITES,
        ]
        next_idx = (order.index(self.library_filter) + 1) % len(order)
        self.library_filter = order[next_idx]
        self.btn_status_filter.config(text=self.library_filter.button_label)
        self.refresh_tree()

    def refresh_tree(self) -> None:
        query = self.search_var.get().strip().lower()
        self._scan_request_id += 1
        request_id = self._scan_request_id

        progress_map = self.repo.get_all_progress_map()
        favorite_keys = set(self.repo.list_favorite_keys())

        if not self.base_path:
            self.tree.delete(*self.tree.get_children())
            if self.library_filter == LibraryFilter.FAVORITES:
                total = 0
                for fav_path in self.repo.list_favorite_paths():
                    if os.path.exists(fav_path) and (not query or query in os.path.basename(fav_path).lower()):
                        self.tree.insert("", "end", text=f"★ {os.path.basename(fav_path)}", values=(fav_path,))
                        total += 1
                self._update_search_count_label(total, query)
            else:
                self._update_search_count_label(0, query)
            return

        category = self.cat_filter.get()
        scan_root = (
            os.path.join(self.base_path, category)
            if category and category != "Tudo"
            else self.base_path
        )
        active_filter = self.library_filter
        base_path_snapshot = self.base_path

        # Pré-carrega mapa de caminhos conhecidos para evitar acesso ao SQLite fora da thread principal
        known_books: Dict[str, str] = {}
        for row in self.repo._conn.execute(
            "SELECT book_id, last_abs_path, rel_path FROM books"
        ).fetchall():
            if row["last_abs_path"]:
                known_books[os.path.abspath(str(row["last_abs_path"]))] = str(row["book_id"])
            if row["rel_path"]:
                known_books[str(row["rel_path"])] = str(row["book_id"])

        def key_resolver(abs_p: str) -> Optional[str]:
            norm = os.path.abspath(abs_p)
            if norm in known_books:
                return known_books[norm]
            try:
                rel = os.path.relpath(norm, base_path_snapshot).replace("\\", "/")
                if rel in known_books:
                    return known_books[rel]
            except ValueError:
                pass
            return norm

        self.search_count_label.config(text="Carregando biblioteca...")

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

    def _apply_scan_results(
        self,
        request_id: int,
        nodes: List[TreeNodeData],
        total_found: int,
        query: str,
        active_filter: LibraryFilter,
    ) -> None:
        if request_id != self._scan_request_id:
            return
        self.tree.delete(*self.tree.get_children())
        expand = bool(query) or active_filter != LibraryFilter.ALL
        self._populate_tree_nodes("", nodes, expand_all=expand)
        self._update_search_count_label(total_found, query)

    def _update_search_count_label(self, total_found: int, query: str) -> None:
        label_text = (
            f"🔍 {total_found} resultado(s)"
            if query
            else f"{total_found} Título(s) encontrado(s)"
        )
        self.search_count_label.config(text=label_text)

    def _populate_tree_nodes(
        self, parent_id: str, nodes: List[TreeNodeData], expand_all: bool
    ) -> None:
        for node in nodes:
            if node.is_dir:
                folder_id = self.tree.insert(
                    parent_id,
                    "end",
                    text=node.display_label,
                    values=(node.full_path,),
                    open=expand_all,
                )
                self._populate_tree_nodes(folder_id, node.children, expand_all)
            else:
                self.tree.insert(
                    parent_id,
                    "end",
                    text=node.display_label,
                    values=(node.full_path,),
                )

    def _on_library_filter_change(self, *_args) -> None:
        if self._search_job is not None:
            self.root.after_cancel(self._search_job)
        self._search_job = self.root.after(SEARCH_DEBOUNCE_MS, self.refresh_tree)

    def _on_tree_select(self, _event: Optional[tk.Event]) -> None:
        selection = self.tree.selection()
        if not selection:
            return
        values = self.tree.item(selection[0], "values")
        if values and self.scanner.is_supported_book(values[0]):
            self.open_book(values[0])
            self.canvas.focus_set()

    def _collect_visible_book_items(self, parent: str = "") -> List[str]:
        items: List[str] = []
        for child in self.tree.get_children(parent):
            values = self.tree.item(child, "values")
            if values and self.scanner.is_supported_book(values[0]):
                items.append(child)
            if self.tree.item(child, "open"):
                items.extend(self._collect_visible_book_items(child))
        return items

    def next_file(self) -> None:
        visible_books = self._collect_visible_book_items()
        if not visible_books:
            return
        current = self.tree.selection()
        if not current or current[0] not in visible_books:
            target = visible_books[0]
        else:
            idx = visible_books.index(current[0])
            if idx + 1 >= len(visible_books):
                return
            target = visible_books[idx + 1]
        self.tree.selection_set(target)
        self.tree.see(target)
        self._on_tree_select(None)

    def prev_file(self) -> None:
        visible_books = self._collect_visible_book_items()
        current = self.tree.selection()
        if not visible_books or not current or current[0] not in visible_books:
            return
        idx = visible_books.index(current[0])
        if idx - 1 < 0:
            return
        target = visible_books[idx - 1]
        self.tree.selection_set(target)
        self.tree.see(target)
        self._on_tree_select(None)

    def close_last_folder(self) -> None:
        if not self._opened_folders_stack:
            return
        folder_id = self._opened_folders_stack.pop()
        if self.tree.exists(folder_id):
            self.tree.item(folder_id, open=False)
            self._closed_folders_stack.append(folder_id)
            self.tree.selection_set(folder_id)
            self.tree.see(folder_id)

    def reopen_last_folder(self) -> None:
        if not self._closed_folders_stack:
            return
        folder_id = self._closed_folders_stack.pop()
        if self.tree.exists(folder_id):
            self.tree.item(folder_id, open=True)
            self._opened_folders_stack.append(folder_id)
            self.tree.selection_set(folder_id)
            self.tree.see(folder_id)

    def _on_folder_open(self, _event: tk.Event) -> None:
        item_id = self.tree.focus()
        if item_id and self.tree.get_children(item_id):
            if item_id not in self._opened_folders_stack:
                self._opened_folders_stack.append(item_id)
            if item_id in self._closed_folders_stack:
                self._closed_folders_stack.remove(item_id)

    # =========================================================================
    # Preferências por Livro e Categoria
    # =========================================================================
    def _infer_book_category(self, book_path: str) -> str:
        if not self.base_path or not book_path:
            return ""
        try:
            rel = os.path.relpath(os.path.abspath(book_path), os.path.abspath(self.base_path))
            parts = rel.replace("\\", "/").split("/")
            if len(parts) > 1 and not parts[0].startswith(".."):
                return parts[0]
        except ValueError:
            pass
        return ""

    def _current_preferences(self) -> ReadingPreferences:
        return ReadingPreferences(
            double_page_mode=self.double_page_mode,
            oriental_reading_mode=self.oriental_reading_mode,
            fit_mode=self.fit_mode,
            color_filter=self.color_filter,
            continuous_scroll_mode=self.continuous_scroll_mode,
        )

    def _persist_current_book_preferences(self) -> None:
        if self.current_book_id:
            self.repo.save_preferences(
                f"book:{self.current_book_id}", self._current_preferences()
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
        self.repo.save_preferences(
            f"cat:{category.lower()}", self._current_preferences()
        )
        self._show_toast(f"✓ Preferências salvas para a categoria '{category}'")

    # =========================================================================
    # Abertura, Renderização Progressiva e Modo Contínuo
    # =========================================================================
    def open_book(self, path: str) -> None:
        if not path or not os.path.exists(path):
            return
        try:
            self.close_book()
            self.doc_service.open_document(path)
            self.current_book_id = self.repo.resolve_book_id(path, self.base_path)
            self.repo.set_setting("last_book", os.path.abspath(path))
            self.repo.record_recent_book(self.current_book_id, path)

            # Aplica preferências memorizadas (livro -> categoria)
            category = self._infer_book_category(path)
            saved_prefs = self.repo.get_preferences(self.current_book_id, category)
            if saved_prefs is not None:
                self.double_page_mode = saved_prefs.double_page_mode
                self.oriental_reading_mode = saved_prefs.oriental_reading_mode
                self.fit_mode = saved_prefs.fit_mode
                self.color_filter = saved_prefs.color_filter
                self.continuous_scroll_mode = saved_prefs.continuous_scroll_mode

            is_fav = self.repo.is_favorite(self.current_book_id)
            self.fav_button.config(text="★" if is_fav else "☆")

            self.page_num = min(
                self.repo.get_progress(self.current_book_id),
                max(0, self.doc_service.page_count - 1),
            )
            self.zoom_scale = 1.0

            self._refresh_notes_sidebar()
            self._refresh_toc_sidebar()
            self._refresh_recent_books_ui()
            self.show_page(fast=False, align_continuous_to_current=True)
            self.root.title(f"{APP_TITLE} — {os.path.basename(path)}")
        except Exception as exc:
            messagebox.showerror(
                "Erro ao Abrir", f"Não foi possível abrir o arquivo:\n{exc}"
            )

    def close_book(self) -> None:
        if self._refine_job is not None:
            self.root.after_cancel(self._refine_job)
            self._refine_job = None

        if self.doc_service.is_open:
            if self.current_book_id:
                self.repo.save_progress(
                    self.current_book_id, self.page_num, self.doc_service.page_count
                )
            self.doc_service.close()

        self.current_book_id = ""
        self._photo = None
        self._last_metrics = None
        self._book_search_term = ""
        self._book_search_pages = []
        self._book_search_cursor = -1
        self._toc_entries = []

        self.canvas.delete("all")
        self.notes_list.delete(0, tk.END)
        self.toc_list.delete(0, tk.END)
        self.canvas.config(scrollregion=(0, 0, 0, 0))
        self.progress_bar["value"] = 0
        self.fav_button.config(text="☆")
        self.root.title(APP_TITLE)
        self._update_status_bar()
        self.refresh_tree()

    def show_page(
        self, fast: bool = False, align_continuous_to_current: bool = False
    ) -> None:
        if not self.doc_service.is_open:
            return
        if self._refine_job is not None:
            self.root.after_cancel(self._refine_job)
            self._refine_job = None

        try:
            self.root.update_idletasks()
            if self.continuous_scroll_mode:
                metrics = self.doc_service.compose_continuous_view(
                    center_page=self.page_num,
                    canvas_width=self.canvas.winfo_width(),
                    canvas_height=self.canvas.winfo_height(),
                    zoom_scale=self.zoom_scale,
                    fit_mode=self.fit_mode,
                    color_filter=self.color_filter,
                    fast_resample=fast,
                )
            else:
                metrics = self.doc_service.compose_view(
                    page_index=self.page_num,
                    canvas_width=self.canvas.winfo_width(),
                    canvas_height=self.canvas.winfo_height(),
                    zoom_scale=self.zoom_scale,
                    double_page=self.double_page_mode,
                    oriental_mode=self.oriental_reading_mode,
                    fit_mode=self.fit_mode,
                    color_filter=self.color_filter,
                    fast_resample=fast,
                )

            self._last_metrics = metrics
            self._photo = ImageTk.PhotoImage(metrics.image)

            self.canvas.delete("all")
            self.canvas.create_image(
                metrics.offset_x, 0, anchor=tk.NW, image=self._photo
            )
            self.canvas.config(scrollregion=self.canvas.bbox("all"))

            if self.continuous_scroll_mode and align_continuous_to_current:
                self._scroll_canvas_to_page_slot(self.page_num)

            self._update_status_bar()
            if self.current_book_id:
                self.repo.save_progress(
                    self.current_book_id, self.page_num, self.doc_service.page_count
                )

            self._draw_page_notes()
            if self._book_search_term:
                self._draw_search_highlights()

            # Renderização Progressiva: agenda refinamento LANCZOS após pausa no folheamento
            if fast:
                self._refine_job = self.root.after(
                    PROGRESSIVE_REFINE_MS, lambda: self.show_page(fast=False)
                )
            else:
                self.doc_service.prefetch_neighbors(
                    self.page_num, self.double_page_mode, self.color_filter
                )
        except Exception as exc:
            print(f"[Render Error] {exc}")

    def _scroll_canvas_to_page_slot(self, target_page: int, offset_ratio: float = 0.0) -> None:
        if self._last_metrics is None or self._last_metrics.total_height <= 0:
            return
        for slot in self._last_metrics.slots:
            if slot.page_index == target_page:
                target_y = slot.y_start + (offset_ratio * slot.height)
                fraction = max(0.0, min(1.0, target_y / self._last_metrics.total_height))
                self.canvas.yview_moveto(fraction)
                return

    def _on_canvas_yscroll(self, first: str, last: str) -> None:
        self.v_canvas_scroll.set(first, last)
        if not self.continuous_scroll_mode or self._last_metrics is None:
            return
        if not self.doc_service.is_open or self._last_metrics.total_height <= 0:
            return

        top_frac = float(first)
        bot_frac = float(last)
        mid_y = ((top_frac + bot_frac) / 2.0) * self._last_metrics.total_height

        for slot in self._last_metrics.slots:
            if slot.y_start <= mid_y <= (slot.y_start + slot.height):
                if slot.page_index != self.page_num:
                    top_y = top_frac * self._last_metrics.total_height
                    rel_in_slot = max(
                        0.0, min(0.95, (top_y - slot.y_start) / max(1, slot.height))
                    )
                    self.page_num = slot.page_index
                    self.show_page(fast=True, align_continuous_to_current=False)
                    self._scroll_canvas_to_page_slot(self.page_num, rel_in_slot)
                break

    def _update_status_bar(self) -> None:
        if self.continuous_scroll_mode:
            mode_layout = "Contínuo"
        else:
            pages = "2 Pág" if self.double_page_mode else "1 Pág"
            direction = "Oriental" if self.oriental_reading_mode else "Ocidental"
            mode_layout = f"{pages} | {direction}"

        mode_fit = (
            "Ajustar Largura"
            if self.fit_mode == FitMode.FIT_WIDTH
            else "Ajustar Página"
        )
        self.mode_status_label.config(
            text=f"{mode_layout} | {mode_fit} | {self.color_filter.label}"
        )
        self.btn_color_filter.config(text=f"🎨 Cor: {self.color_filter.label} (K)")
        self.zoom_label.config(text=f"Zoom: {int(round(self.zoom_scale * 100))}%")

        if self.doc_service.is_open and self.doc_service.page_count > 0:
            total = self.doc_service.page_count
            current = self.page_num + 1
            percent = (current / total) * 100.0
            self.page_label.config(text=f"{current} / {total} ({percent:.1f}%)")
            self.progress_bar["maximum"] = total
            self.progress_bar["value"] = current
        else:
            self.page_label.config(text="0 / 0 (0.0%)")
            self.progress_bar["value"] = 0

    def next_page(self) -> None:
        if not self.doc_service.is_open:
            return
        step = 2 if (self.double_page_mode and not self.continuous_scroll_mode) else 1
        max_page = self.doc_service.page_count - 1
        if self.page_num < max_page:
            self.page_num = min(self.page_num + step, max_page)
            self.show_page(fast=True, align_continuous_to_current=True)
            if not self.continuous_scroll_mode:
                self.canvas.yview_moveto(0)

    def prev_page(self) -> None:
        if not self.doc_service.is_open:
            return
        step = 2 if (self.double_page_mode and not self.continuous_scroll_mode) else 1
        if self.page_num > 0:
            self.page_num = max(0, self.page_num - step)
            self.show_page(fast=True, align_continuous_to_current=True)
            if not self.continuous_scroll_mode:
                self.canvas.yview_moveto(0)

    def _on_jump_to_page(self, _event: Optional[tk.Event] = None) -> None:
        if not self.doc_service.is_open:
            return
        raw_value = self.page_input.get().strip()
        try:
            target = int(raw_value) - 1
        except ValueError:
            messagebox.showerror("Entrada Inválida", "Digite apenas números inteiros.")
            return

        total = self.doc_service.page_count
        if 0 <= target < total:
            self.page_num = target
            self.show_page(fast=False, align_continuous_to_current=True)
            self.canvas.focus_set()
            self.page_input.delete(0, tk.END)
        else:
            messagebox.showwarning(
                "Página Inválida", f"Informe um número entre 1 e {total}."
            )

    # =========================================================================
    # Zoom, Pan, Cópia de Texto (Shift+Arrastar) e Busca Interna (Ctrl+F)
    # =========================================================================
    def _on_zoom(self, event: tk.Event) -> None:
        if not self.doc_service.is_open:
            return
        if event.delta > 0:
            self.zoom_scale *= ZOOM_STEP_FACTOR
        else:
            self.zoom_scale /= ZOOM_STEP_FACTOR
        self.zoom_scale = max(MIN_ZOOM, min(self.zoom_scale, MAX_ZOOM))
        self.show_page(fast=True)

    def reset_zoom(self) -> None:
        self.zoom_scale = 1.0
        self.show_page(fast=False, align_continuous_to_current=True)
        if not self.continuous_scroll_mode:
            self.canvas.xview_moveto(0)
            self.canvas.yview_moveto(0)

    def _on_drag_start(self, event: tk.Event) -> None:
        self.canvas.config(cursor="hand1")
        self._drag_origin["x"] = event.x
        self._drag_origin["y"] = event.y

    def _on_drag_motion(self, event: tk.Event) -> None:
        if not self.doc_service.is_open:
            return
        delta_x = event.x - self._drag_origin["x"]
        delta_y = event.y - self._drag_origin["y"]
        self.canvas.xview_scroll(-delta_x, "units")
        self.canvas.yview_scroll(-delta_y, "units")
        self._drag_origin["x"] = event.x
        self._drag_origin["y"] = event.y

    def _on_mousewheel(self, event: tk.Event) -> None:
        delta = -1 * (event.delta // 120) if event.delta else 0
        self.canvas.yview_scroll(delta, "units")

    # --- Cópia Rápida de Texto (Shift + Botão Esquerdo) ---
    def _on_text_select_start(self, event: tk.Event) -> None:
        if not self.doc_service.is_open or self._last_metrics is None:
            return
        self.canvas.config(cursor="crosshair")
        cx = self.canvas.canvasx(event.x)
        cy = self.canvas.canvasy(event.y)
        self._sel_origin = (cx, cy)
        self.canvas.delete("text_selection")
        self._sel_rect_id = self.canvas.create_rectangle(
            cx,
            cy,
            cx,
            cy,
            outline=THEME.selection_outline,
            fill=THEME.selection_outline,
            stipple="gray25",
            width=2,
            tags="text_selection",
        )

    def _on_text_select_motion(self, event: tk.Event) -> None:
        if self._sel_origin is None or self._sel_rect_id is None:
            return
        cx = self.canvas.canvasx(event.x)
        cy = self.canvas.canvasy(event.y)
        self.canvas.coords(
            self._sel_rect_id, self._sel_origin[0], self._sel_origin[1], cx, cy
        )

    def _on_text_select_end(self, event: tk.Event) -> None:
        self.canvas.config(cursor="hand2")
        if self._sel_origin is None or self._last_metrics is None:
            self.canvas.delete("text_selection")
            return

        x0, y0 = self._sel_origin
        x1 = self.canvas.canvasx(event.x)
        y1 = self.canvas.canvasy(event.y)
        self._sel_origin = None
        self._sel_rect_id = None
        self.canvas.delete("text_selection")

        sel_x0, sel_x1 = min(x0, x1), max(x0, x1)
        sel_y0, sel_y1 = min(y0, y1), max(y0, y1)
        if (sel_x1 - sel_x0) < 4 or (sel_y1 - sel_y0) < 4:
            return

        extracted_parts: List[str] = []
        offset_x = self._last_metrics.offset_x

        for slot in self._last_metrics.slots:
            slot_x0 = offset_x + slot.x_start
            slot_x1 = slot_x0 + slot.width
            slot_y0 = slot.y_start
            slot_y1 = slot_y0 + slot.height

            inter_x0 = max(sel_x0, slot_x0)
            inter_y0 = max(sel_y0, slot_y0)
            inter_x1 = min(sel_x1, slot_x1)
            inter_y1 = min(sel_y1, slot_y1)

            if inter_x1 > inter_x0 and inter_y1 > inter_y0 and slot.scale > 0:
                pdf_rect = (
                    (inter_x0 - slot_x0) / slot.scale,
                    (inter_y0 - slot_y0) / slot.scale,
                    (inter_x1 - slot_x0) / slot.scale,
                    (inter_y1 - slot_y0) / slot.scale,
                )
                text = self.doc_service.extract_text_in_rect(slot.page_index, pdf_rect)
                if text:
                    extracted_parts.append(text)

        copied = "\n".join(extracted_parts).strip()
        if copied:
            self.root.clipboard_clear()
            self.root.clipboard_append(copied)
            self._show_toast(f"✓ Texto copiado ({len(copied)} caracteres)")
        else:
            self._show_toast("Nenhum texto selecionável nesta área")

    # --- Busca Interna (Ctrl+F) ---
    def open_in_book_search(self) -> None:
        if not self.doc_service.is_open:
            return
        if not self.show_search_bar:
            self.show_search_bar = True
            self.in_book_search_bar.pack(
                side=tk.TOP, fill=tk.X, before=self.content_layout
            )
        self.in_book_search_bar.focus_input()

    def close_in_book_search(self) -> None:
        if self.show_search_bar:
            self.show_search_bar = False
            self.in_book_search_bar.pack_forget()
        self._book_search_term = ""
        self._book_search_pages = []
        self._book_search_cursor = -1
        self.in_book_search_bar.set_status("")
        self.canvas.delete("search_highlight")
        self.canvas.focus_set()

    def execute_in_book_search(self, term: str) -> None:
        cleaned = term.strip()
        if not cleaned or not self.doc_service.is_open:
            self._book_search_term = ""
            self._book_search_pages = []
            self.in_book_search_bar.set_status("")
            self.canvas.delete("search_highlight")
            return

        self._book_search_term = cleaned
        self._book_search_pages = self.doc_service.search_all_pages(cleaned)

        if not self._book_search_pages:
            self._book_search_cursor = -1
            self.in_book_search_bar.set_status("0 páginas encontradas")
            self.canvas.delete("search_highlight")
            return

        next_idx = 0
        for i, p in enumerate(self._book_search_pages):
            if p >= self.page_num:
                next_idx = i
                break
        self._book_search_cursor = next_idx
        self._jump_to_search_cursor()

    def next_search_match(self) -> None:
        if not self._book_search_pages:
            return
        self._book_search_cursor = (self._book_search_cursor + 1) % len(
            self._book_search_pages
        )
        self._jump_to_search_cursor()

    def prev_search_match(self) -> None:
        if not self._book_search_pages:
            return
        self._book_search_cursor = (self._book_search_cursor - 1) % len(
            self._book_search_pages
        )
        self._jump_to_search_cursor()

    def _jump_to_search_cursor(self) -> None:
        target_page = self._book_search_pages[self._book_search_cursor]
        self.in_book_search_bar.set_status(
            f"Ocorrência {self._book_search_cursor + 1} / {len(self._book_search_pages)} "
            f"(Pág {target_page + 1})"
        )
        self.page_num = target_page
        self.show_page(fast=False, align_continuous_to_current=True)

    def _draw_search_highlights(self) -> None:
        if self._last_metrics is None or not self._book_search_term:
            return
        self.canvas.delete("search_highlight")
        offset_x = self._last_metrics.offset_x

        for slot in self._last_metrics.slots:
            rects = self.doc_service.search_rects_on_page(
                slot.page_index, self._book_search_term
            )
            for x0, y0, x1, y1 in rects:
                self.canvas.create_rectangle(
                    offset_x + slot.x_start + (x0 * slot.scale),
                    slot.y_start + (y0 * slot.scale),
                    offset_x + slot.x_start + (x1 * slot.scale),
                    slot.y_start + (y1 * slot.scale),
                    fill="yellow",
                    stipple="gray50",
                    outline="orange",
                    width=2,
                    tags="search_highlight",
                )

    # =========================================================================
    # Favoritos, Modos de Exibição, Filtros de Cor e Menu
    # =========================================================================
    def toggle_favorite(self) -> None:
        if not self.doc_service.is_open or not self.current_book_id:
            return
        is_fav = self.repo.toggle_favorite(self.current_book_id)
        self.fav_button.config(text="★" if is_fav else "☆")
        self.refresh_tree()

    def toggle_night_filter(self) -> None:
        self.color_filter = (
            ColorFilter.NORMAL
            if self.color_filter == ColorFilter.NIGHT
            else ColorFilter.NIGHT
        )
        self._persist_current_book_preferences()
        if self.doc_service.is_open:
            self.show_page(fast=False)
        else:
            self._update_status_bar()

    def cycle_color_filter(self) -> None:
        order = [
            ColorFilter.NORMAL,
            ColorFilter.NIGHT,
            ColorFilter.SEPIA,
            ColorFilter.HIGH_CONTRAST,
        ]
        self.color_filter = order[(order.index(self.color_filter) + 1) % len(order)]
        self._persist_current_book_preferences()
        if self.doc_service.is_open:
            self.show_page(fast=False)
        else:
            self._update_status_bar()

    def toggle_continuous_mode(self) -> None:
        self.continuous_scroll_mode = not self.continuous_scroll_mode
        if self.continuous_scroll_mode:
            self.double_page_mode = False
        self._persist_current_book_preferences()
        if self.doc_service.is_open:
            self.show_page(fast=False, align_continuous_to_current=True)
        else:
            self._update_status_bar()

    def toggle_page_mode(self) -> None:
        self.double_page_mode = not self.double_page_mode
        if self.double_page_mode:
            self.continuous_scroll_mode = False
        self._persist_current_book_preferences()
        if self.doc_service.is_open:
            self.show_page(fast=False)
        else:
            self._update_status_bar()

    def toggle_reading_direction(self) -> None:
        self.oriental_reading_mode = not self.oriental_reading_mode
        self._persist_current_book_preferences()
        if self.doc_service.is_open:
            self.show_page(fast=False)
        else:
            self._update_status_bar()

    def toggle_fit_mode(self) -> None:
        self.fit_mode = (
            FitMode.FIT_WIDTH
            if self.fit_mode == FitMode.FIT_PAGE
            else FitMode.FIT_PAGE
        )
        self.zoom_scale = 1.0
        self._persist_current_book_preferences()
        if self.doc_service.is_open:
            self.show_page(fast=False, align_continuous_to_current=True)
            if not self.continuous_scroll_mode:
                self.canvas.xview_moveto(0)
                self.canvas.yview_moveto(0)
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
            label="📝 Painel de Notas (N)",
            command=lambda: self.toggle_right_panel("notes"),
        )
        menu.add_command(
            label="📑 Sumário / Capítulos (T)",
            command=lambda: self.toggle_right_panel("toc"),
        )
        menu.add_separator()
        menu.add_command(
            label="📜 Leitura Contínua: ATIVA (V)"
            if self.continuous_scroll_mode
            else "📜 Leitura Contínua: OFF (V)",
            command=self.toggle_continuous_mode,
        )
        menu.add_command(
            label="📖 Modo: 2 Páginas (+)"
            if self.double_page_mode
            else "📖 Modo: 1 Página (+)",
            command=self.toggle_page_mode,
        )
        menu.add_command(
            label="⇄ Sentido: Oriental (=)"
            if self.oriental_reading_mode
            else "⇄ Sentido: Ocidental (=)",
            command=self.toggle_reading_direction,
        )
        menu.add_command(
            label="↔️ Ajuste: Largura (W)"
            if self.fit_mode == FitMode.FIT_WIDTH
            else "🖼️ Ajuste: Página Inteira (W)",
            command=self.toggle_fit_mode,
        )
        menu.add_command(
            label=f"🎨 Filtro de Cor: {self.color_filter.label} (K)",
            command=self.cycle_color_filter,
        )
        menu.add_separator()
        menu.add_command(
            label="💾 Salvar Preferências para Categoria Atual",
            command=self.save_preferences_for_current_category,
        )
        menu.add_command(label="🔍 Resetar Zoom (0)", command=self.reset_zoom)
        menu.add_separator()
        menu.add_command(
            label="⌨️ Todos os Comandos (F1)", command=self.show_shortcuts_dialog
        )

        try:
            x = self.btn_menu.winfo_rootx()
            y = self.btn_menu.winfo_rooty() + self.btn_menu.winfo_height()
            menu.post(x, y)
        except tk.TclError:
            menu.post(self.root.winfo_pointerx(), self.root.winfo_pointery())

    def toggle_fullscreen(self) -> None:
        self.is_fullscreen = not self.is_fullscreen
        self.root.attributes("-fullscreen", self.is_fullscreen)

        if self.is_fullscreen:
            for widget in (self.side_frame, self.top_bar, self.progress_frame):
                widget.pack_forget()
        else:
            self.side_frame.pack(side=tk.LEFT, fill=tk.Y)
            self.top_bar.pack(side=tk.TOP, fill=tk.X, before=self.content_layout)
            self.content_layout.pack(expand=True, fill=tk.BOTH)
            self.progress_frame.pack(side=tk.BOTTOM, fill=tk.X)

        self.root.after(100, lambda: self.show_page(fast=False))

    def exit_fullscreen(self) -> None:
        if self.is_fullscreen:
            self.toggle_fullscreen()

    def toggle_right_panel(self, tab: str) -> None:
        if self.show_right_panel and self.right_panel_tab == tab:
            self.show_right_panel = False
            self.right_sidebar.pack_forget()
            if self.doc_service.is_open:
                self.show_page(fast=False)
            return
        self.open_right_panel(tab)

    def open_right_panel(self, tab: str) -> None:
        self.right_panel_tab = tab
        if not self.show_right_panel:
            self.show_right_panel = True
            self.right_sidebar.pack(side=tk.RIGHT, fill=tk.Y)

        if tab == "notes":
            self.toc_panel_frame.pack_forget()
            self.notes_panel_frame.pack(expand=True, fill=tk.BOTH)
            self.btn_tab_notes.config(bg=THEME.accent, fg=THEME.text_primary)
            self.btn_tab_toc.config(bg=THEME.bg_surface, fg=THEME.text_secondary)
            self._refresh_notes_sidebar()
        else:
            self.notes_panel_frame.pack_forget()
            self.toc_panel_frame.pack(expand=True, fill=tk.BOTH)
            self.btn_tab_toc.config(bg=THEME.accent, fg=THEME.text_primary)
            self.btn_tab_notes.config(bg=THEME.bg_surface, fg=THEME.text_secondary)
            self._refresh_toc_sidebar()

        if self.doc_service.is_open:
            self.show_page(fast=False)

    def _on_tree_mouse_move(self, event: tk.Event) -> None:
        item_id = self.tree.identify_row(event.y)
        if item_id:
            text = self.tree.item(item_id, "text")
            self.tooltip.show(text, event.x_root, event.y_root)
        else:
            self.tooltip.hide()

    # =========================================================================
    # Sumário (TOC)
    # =========================================================================
    def _refresh_toc_sidebar(self) -> None:
        self.toc_list.delete(0, tk.END)
        self._toc_entries = []
        if not self.doc_service.is_open:
            return

        entries = self.doc_service.get_toc()
        if not entries:
            self.toc_list.insert(tk.END, "(Sem sumário neste documento)")
            return

        self._toc_entries = entries
        for entry in entries:
            indent = "  " * max(0, entry.level - 1)
            self.toc_list.insert(
                tk.END, f"{indent}{entry.title} (p.{entry.page + 1})"
            )

    def _on_toc_selected(self, _event: tk.Event) -> None:
        selection = self.toc_list.curselection()
        if not selection or not self._toc_entries:
            return
        idx = selection[0]
        if idx < len(self._toc_entries):
            self.page_num = self._toc_entries[idx].page
            self.show_page(fast=False, align_continuous_to_current=True)
            if not self.continuous_scroll_mode:
                self.canvas.yview_moveto(0)

    # =========================================================================
    # Anotações e Exportação por Capítulo
    # =========================================================================
    def _find_slot_at(self, canvas_x: float, canvas_y: float) -> Optional[PageSlot]:
        if self._last_metrics is None:
            return None
        local_x = canvas_x - self._last_metrics.offset_x
        for slot in self._last_metrics.slots:
            if (
                slot.x_start <= local_x <= (slot.x_start + slot.width)
                and slot.y_start <= canvas_y <= (slot.y_start + slot.height)
            ):
                return slot
        return None

    def _on_right_click_canvas(self, event: tk.Event) -> None:
        if not self.doc_service.is_open or self._last_metrics is None:
            return

        canvas_x = self.canvas.canvasx(event.x)
        canvas_y = self.canvas.canvasy(event.y)
        slot = self._find_slot_at(canvas_x, canvas_y)
        if slot is None:
            return

        local_x = canvas_x - self._last_metrics.offset_x
        rel_x = (local_x - slot.x_start) / slot.width
        rel_y = (canvas_y - slot.y_start) / slot.height

        NoteEditorDialog(
            self.root,
            is_edit=False,
            on_save=lambda text: self._create_note(slot.page_index, rel_x, rel_y, text),
        )

    def _create_note(
        self, page_index: int, rel_x: float, rel_y: float, content: str
    ) -> None:
        self.repo.add_note(
            self.current_book_id, page_index, rel_x, rel_y, content
        )
        self._refresh_notes_sidebar()
        self.show_page(fast=False)

    def _edit_note(self, note: NoteRecord) -> None:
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

    def _draw_page_notes(self) -> None:
        if not self.doc_service.is_open or self._last_metrics is None or not self.current_book_id:
            return

        slots_by_page = {slot.page_index: slot for slot in self._last_metrics.slots}
        notes = self.repo.get_notes_for_pages(
            self.current_book_id, slots_by_page.keys()
        )
        offset_x = self._last_metrics.offset_x

        for note in notes:
            slot = slots_by_page.get(note.page)
            if slot is None:
                continue

            nx = offset_x + slot.x_start + (note.rel_x * slot.width)
            ny = slot.y_start + (note.rel_y * slot.height)

            rect_id = self.canvas.create_rectangle(
                nx,
                ny,
                nx + 18,
                ny + 18,
                fill=THEME.note_pin,
                outline="#000000",
                width=1,
                tags="note_icon",
            )
            text_id = self.canvas.create_text(
                nx + 9, ny + 9, text="📝", font=("Arial", 10), tags="note_icon"
            )

            for item in (rect_id, text_id):
                self.canvas.tag_bind(
                    item, "<Button-1>", lambda _e, n=note: self._edit_note(n)
                )
                self.canvas.tag_bind(
                    item, "<Enter>", lambda _e: self.canvas.config(cursor="hand2")
                )
                self.canvas.tag_bind(
                    item, "<Leave>", lambda _e: self.canvas.config(cursor="hand2")
                )

    def _refresh_notes_sidebar(self) -> None:
        self.notes_list.delete(0, tk.END)
        self._notes_index_map = []
        if not self.doc_service.is_open or not self.current_book_id:
            return

        for note in self.repo.get_all_notes_for_book(self.current_book_id):
            preview = note.content.replace("\n", " ")[:24]
            self.notes_list.insert(tk.END, f"Pág {note.page + 1}: {preview}...")
            self._notes_index_map.append(note.page)

    def _on_note_selected(self, _event: tk.Event) -> None:
        selection = self.notes_list.curselection()
        if not selection:
            return
        self.page_num = self._notes_index_map[selection[0]]
        self.show_page(fast=False, align_continuous_to_current=True)

    def export_notes(self) -> None:
        if not self.doc_service.is_open or not self.current_book_id:
            messagebox.showinfo("Exportar Notas", "Abra um livro primeiro.")
            return

        notes = self.repo.get_all_notes_for_book(self.current_book_id)
        if not notes:
            messagebox.showinfo("Exportar Notas", "Este livro ainda não possui notas.")
            return

        book_name = os.path.splitext(os.path.basename(self.doc_service.file_path))[0]
        save_path = filedialog.asksaveasfilename(
            title="Exportar Notas por Capítulo",
            initialfile=f"notas_{book_name}.md",
            defaultextension=".md",
            filetypes=[("Markdown", "*.md"), ("Texto Simples", "*.txt")],
        )
        if not save_path:
            return

        fmt = "txt" if save_path.lower().endswith(".txt") else "md"
        toc = self.doc_service.get_toc()
        content = format_notes_export(book_name, notes, toc, fmt=fmt)

        try:
            with open(save_path, "w", encoding="utf-8") as handle:
                handle.write(content)
            self._show_toast("✓ Notas exportadas com sucesso!")
        except OSError as exc:
            messagebox.showerror("Erro ao Exportar", f"Não foi possível salvar:\n{exc}")


def main() -> None:
    root = tk.Tk()
    LibraryReaderApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
