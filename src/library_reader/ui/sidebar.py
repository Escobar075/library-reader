"""Barra lateral esquerda moderna (CustomTkinter): Biblioteca, Recentes, Categorias e Árvore."""

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk
from typing import Any

import customtkinter as ctk

from library_reader.config import THEME
from library_reader.domain.enums import LibraryFilter
from library_reader.domain.models import TreeNodeData
from library_reader.ui.dialogs import Tooltip
from library_reader.ui.icons import IconProvider


class LibrarySidebar(ctk.CTkFrame):
    """Encapsula os controles modernos de navegação da biblioteca local."""

    def __init__(
        self,
        parent: Any,
        icons: IconProvider,
        on_select_library: Callable[[], None],
        on_recent_selected: Callable[[int], None],
        on_category_change: Callable[[], None],
        on_search_change: Callable[[], None],
        on_cycle_filter: Callable[[], None],
        on_close_book: Callable[[], None],
        on_tree_select: Callable[[], None],
        on_folder_open: Callable[[], None],
    ) -> None:
        super().__init__(parent, width=300, fg_color=THEME.bg_side, corner_radius=0)
        self.pack_propagate(False)
        self._on_category_change = on_category_change

        inner = ctk.CTkFrame(self, fg_color="transparent")
        inner.pack(expand=True, fill="both", padx=12, pady=12)

        ctk.CTkButton(
            inner,
            text="Selecionar Biblioteca",
            image=icons.get("folder", THEME.text_primary, 15),
            compound="left",
            command=on_select_library,
            fg_color=THEME.accent,
            hover_color=THEME.accent_highlight,
            text_color=THEME.text_primary,
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            height=34,
            corner_radius=8,
        ).pack(pady=(0, 10), fill="x")

        ctk.CTkLabel(
            inner,
            text="CONTINUAR LENDO",
            text_color=THEME.text_muted,
            font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"),
        ).pack(pady=(2, 4), anchor="w")

        recent_box = ctk.CTkFrame(
            inner, fg_color=THEME.bg_input, corner_radius=8, border_width=1, border_color="#1f1f28"
        )
        recent_box.pack(fill="x", pady=(0, 10))

        self.recent_list = tk.Listbox(
            recent_box,
            height=4,
            bg=THEME.bg_input,
            fg=THEME.text_secondary,
            selectbackground=THEME.accent_highlight,
            selectforeground=THEME.text_primary,
            borderwidth=0,
            highlightthickness=0,
            font=("Segoe UI", 9),
        )
        self.recent_list.pack(fill="x", padx=6, pady=4)
        self.recent_list.bind(
            "<<ListboxSelect>>",
            lambda _e: self._handle_recent_click(on_recent_selected),
        )

        ctk.CTkLabel(
            inner,
            text="CATEGORIA",
            text_color=THEME.text_muted,
            font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"),
        ).pack(pady=(2, 4), anchor="w")

        self.cat_filter = ctk.CTkOptionMenu(
            inner,
            values=["Tudo"],
            command=lambda _v: self._on_category_change(),
            fg_color=THEME.bg_input,
            button_color=THEME.bg_surface,
            button_hover_color=THEME.accent_highlight,
            dropdown_fg_color=THEME.bg_surface,
            text_color=THEME.text_primary,
            height=30,
            corner_radius=8,
            font=ctk.CTkFont(family="Segoe UI", size=12),
        )
        self.cat_filter.set("Tudo")
        self.cat_filter.pack(pady=(0, 10), fill="x")

        ctk.CTkLabel(
            inner,
            text="FILTRAR BIBLIOTECA",
            text_color=THEME.text_muted,
            font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"),
        ).pack(pady=(2, 4), anchor="w")

        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *_a: on_search_change())
        self.search_entry = ctk.CTkEntry(
            inner,
            textvariable=self.search_var,
            placeholder_text="Buscar título...",
            fg_color=THEME.bg_input,
            border_color="#262632",
            text_color=THEME.text_primary,
            height=30,
            corner_radius=8,
            font=ctk.CTkFont(family="Segoe UI", size=12),
        )
        self.search_entry.pack(fill="x", pady=(0, 4))

        self.search_count_label = ctk.CTkLabel(
            inner,
            text="0 títulos",
            text_color=THEME.text_muted,
            font=ctk.CTkFont(family="Segoe UI", size=10, slant="italic"),
        )
        self.search_count_label.pack(anchor="w")

        self._build_tree(inner, on_tree_select, on_folder_open)

        self.btn_status_filter = ctk.CTkButton(
            inner,
            text=LibraryFilter.ALL.button_label,
            command=on_cycle_filter,
            fg_color=THEME.bg_surface,
            hover_color=THEME.bg_hover,
            text_color=THEME.text_primary,
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            height=32,
            corner_radius=8,
        )
        self.btn_status_filter.pack(pady=(6, 4), fill="x")

        ctk.CTkButton(
            inner,
            text="Fechar Livro",
            image=icons.get("close", THEME.text_primary, 13),
            compound="left",
            command=on_close_book,
            fg_color=THEME.danger,
            hover_color="#a31515",
            text_color=THEME.text_primary,
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            height=32,
            corner_radius=8,
        ).pack(pady=(2, 0), fill="x")

    def _build_tree(
        self,
        parent: Any,
        on_tree_select: Callable[[], None],
        on_folder_open: Callable[[], None],
    ) -> None:
        tree_frame = ctk.CTkFrame(
            parent, fg_color=THEME.bg_side, corner_radius=8, border_width=1, border_color="#1c1c24"
        )
        tree_frame.pack(expand=True, fill="both", pady=6)

        self.tree = ttk.Treeview(
            tree_frame,
            columns=("path",),
            show="tree",
            selectmode="browse",
        )
        self.tree.column("#0", width=600, minwidth=1000, stretch=tk.NO)
        self.tree.column("path", width=0, stretch=tk.NO)

        v_scroll = ctk.CTkScrollbar(
            tree_frame,
            orientation="vertical",
            command=self.tree.yview,
            fg_color=THEME.bg_side,
            button_color="#262630",
            button_hover_color=THEME.accent_highlight,
        )
        h_scroll = ctk.CTkScrollbar(
            tree_frame,
            orientation="horizontal",
            command=self.tree.xview,
            fg_color=THEME.bg_side,
            button_color="#262630",
            button_hover_color=THEME.accent_highlight,
        )
        self.tree.configure(yscrollcommand=v_scroll.set, xscrollcommand=h_scroll.set)

        self.tree.grid(row=0, column=0, sticky="nsew", padx=(4, 0), pady=(4, 0))
        v_scroll.grid(row=0, column=1, sticky="ns", pady=(4, 0))
        h_scroll.grid(row=1, column=0, sticky="ew", padx=(4, 0))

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
        values = categories if categories else ["Tudo"]
        self.cat_filter.configure(values=values)
        self.cat_filter.set(values[0])

    def set_filter_button(self, library_filter: LibraryFilter) -> None:
        self.btn_status_filter.configure(text=library_filter.button_label)

    def set_search_count(self, total_found: int, query: str) -> None:
        label = (
            f"{total_found} resultado(s)" if query else f"{total_found} título(s) encontrado(s)"
        )
        self.search_count_label.configure(text=label)

    def set_loading(self) -> None:
        self.search_count_label.configure(text="Carregando biblioteca...")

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
