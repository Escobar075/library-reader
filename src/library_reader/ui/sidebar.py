"""Componente de barra lateral esquerda (Biblioteca, Recentes, Categorias e Árvore)."""

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from library_reader.config import THEME
from library_reader.domain.enums import LibraryFilter
from library_reader.domain.models import TreeNodeData
from library_reader.ui.dialogs import Tooltip


class LibrarySidebar(tk.Frame):
    """Encapsula os controles de navegação da biblioteca local."""

    def __init__(
        self,
        parent: tk.Misc,
        on_select_library: Callable[[], None],
        on_recent_selected: Callable[[int], None],
        on_category_change: Callable[[], None],
        on_search_change: Callable[[], None],
        on_cycle_filter: Callable[[], None],
        on_close_book: Callable[[], None],
        on_tree_select: Callable[[], None],
        on_folder_open: Callable[[], None],
    ) -> None:
        super().__init__(parent, width=290, bg=THEME.bg_side, padx=14, pady=10)
        self.pack_propagate(False)

        tk.Button(
            self,
            text="📁 Selecionar Biblioteca",
            command=on_select_library,
            bg=THEME.accent,
            fg=THEME.text_primary,
            relief="flat",
            font=("Segoe UI", 9, "bold"),
            pady=8,
            cursor="hand2",
        ).pack(pady=(6, 6), fill=tk.X)

        tk.Label(
            self,
            text="⏱️ CONTINUAR LENDO",
            bg=THEME.bg_side,
            fg=THEME.text_muted,
            font=("Segoe UI", 7, "bold"),
        ).pack(pady=(6, 2), anchor="w")

        self.recent_list = tk.Listbox(
            self,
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
        self.recent_list.bind(
            "<<ListboxSelect>>",
            lambda _e: self._handle_recent_click(on_recent_selected),
        )

        tk.Label(
            self,
            text="CATEGORIA",
            bg=THEME.bg_side,
            fg=THEME.text_muted,
            font=("Segoe UI", 7, "bold"),
        ).pack(pady=(4, 0), anchor="w")

        self.cat_filter = ttk.Combobox(self, state="readonly")
        self.cat_filter.pack(pady=4, fill=tk.X)
        self.cat_filter.bind("<<ComboboxSelected>>", lambda _e: on_category_change())

        tk.Label(
            self,
            text="FILTRAR BIBLIOTECA",
            bg=THEME.bg_side,
            fg=THEME.text_muted,
            font=("Segoe UI", 7, "bold"),
        ).pack(pady=(10, 0), anchor="w")

        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *_a: on_search_change())
        self.search_entry = tk.Entry(
            self,
            textvariable=self.search_var,
            bg=THEME.bg_input,
            fg=THEME.text_primary,
            borderwidth=0,
            insertbackground=THEME.text_primary,
        )
        self.search_entry.pack(fill=tk.X, pady=4, ipady=3)

        self.search_count_label = tk.Label(
            self,
            text="0 títulos",
            bg=THEME.bg_side,
            fg="#666666",
            font=("Segoe UI", 8, "italic"),
        )
        self.search_count_label.pack(anchor="w")

        self._build_tree(on_tree_select, on_folder_open)

        self.btn_status_filter = tk.Button(
            self,
            text=LibraryFilter.ALL.button_label,
            command=on_cycle_filter,
            bg="#333333",
            fg=THEME.text_primary,
            relief="flat",
            font=("Segoe UI", 9, "bold"),
            pady=7,
            cursor="hand2",
        )
        self.btn_status_filter.pack(pady=4, fill=tk.X)

        tk.Button(
            self,
            text="❌ Fechar Livro",
            command=on_close_book,
            bg=THEME.danger,
            fg=THEME.text_primary,
            relief="flat",
            font=("Segoe UI", 9, "bold"),
            pady=7,
            cursor="hand2",
        ).pack(pady=4, fill=tk.X)

    def _build_tree(
        self,
        on_tree_select: Callable[[], None],
        on_folder_open: Callable[[], None],
    ) -> None:
        tree_frame = tk.Frame(self, bg=THEME.bg_side)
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

        self.tree.bind("<<TreeviewSelect>>", lambda _e: on_tree_select())
        self.tree.bind("<<TreeviewOpen>>", lambda _e: on_folder_open())

        self._tooltip = Tooltip(self.tree)
        self.tree.bind("<Motion>", self._on_tree_mouse_move)
        self.tree.bind("<Leave>", lambda _e: self._tooltip.hide())

    def _handle_recent_click(self, callback: Callable[[int], None]) -> None:
        selection = self.recent_list.curselection()
        if selection:
            callback(int(selection[0]))

    def _on_tree_mouse_move(self, event: tk.Event) -> None:
        item_id = self.tree.identify_row(event.y)
        if item_id:
            self._tooltip.show(self.tree.item(item_id, "text"), event.x_root, event.y_root)
        else:
            self._tooltip.hide()

    def set_categories(self, categories: list[str]) -> None:
        self.cat_filter["values"] = categories
        if categories:
            self.cat_filter.current(0)

    def set_filter_button(self, library_filter: LibraryFilter) -> None:
        self.btn_status_filter.config(text=library_filter.button_label)

    def set_search_count(self, total_found: int, query: str) -> None:
        label = (
            f"🔍 {total_found} resultado(s)" if query else f"{total_found} Título(s) encontrado(s)"
        )
        self.search_count_label.config(text=label)

    def set_loading(self) -> None:
        self.search_count_label.config(text="Carregando biblioteca...")

    def set_recent_entries(self, labels: list[str]) -> None:
        self.recent_list.delete(0, tk.END)
        if not labels:
            self.recent_list.insert(tk.END, "(Nenhum livro recente)")
            return
        for text in labels:
            self.recent_list.insert(tk.END, text)

    def populate_tree(self, nodes: list[TreeNodeData], expand_all: bool) -> None:
        self.tree.delete(*self.tree.get_children())
        self._insert_nodes("", nodes, expand_all)

    def _insert_nodes(self, parent_id: str, nodes: list[TreeNodeData], expand_all: bool) -> None:
        for node in nodes:
            if node.is_dir:
                folder_id = self.tree.insert(
                    parent_id,
                    "end",
                    text=node.display_label,
                    values=(node.full_path,),
                    open=expand_all,
                )
                self._insert_nodes(folder_id, node.children, expand_all)
            else:
                self.tree.insert(
                    parent_id,
                    "end",
                    text=node.display_label,
                    values=(node.full_path,),
                )
