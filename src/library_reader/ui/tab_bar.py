"""Barra horizontal moderna de abas (CustomTkinter) para múltiplos livros abertos."""

import os
from collections.abc import Callable
from typing import Any

import customtkinter as ctk

from library_reader.config import THEME
from library_reader.ui.state import BookTab


class BookTabBar(ctk.CTkFrame):
    """Exibe os livros abertos em abas arredondadas com fechamento individual."""

    def __init__(
        self,
        parent: Any,
        on_select_tab: Callable[[int], None],
        on_close_tab: Callable[[int], None],
    ) -> None:
        super().__init__(parent, fg_color=THEME.bg_side, height=36, corner_radius=0)
        self._on_select_tab = on_select_tab
        self._on_close_tab = on_close_tab
        self.pack_propagate(False)

    def render_tabs(self, tabs: list[BookTab], active_index: int) -> None:
        """Reconstrói visualmente a lista de abas destacando o livro ativo."""
        for child in self.winfo_children():
            child.destroy()

        for idx, tab in enumerate(tabs):
            is_active = idx == active_index
            bg = THEME.bg_surface if is_active else "#111116"
            fg = THEME.text_primary if is_active else THEME.text_muted
            border = THEME.accent_highlight if is_active else "#22222a"

            pill = ctk.CTkFrame(
                self,
                fg_color=bg,
                border_color=border,
                border_width=1,
                corner_radius=8,
                height=28,
            )
            pill.pack(side="left", padx=(6, 0), pady=4)

            short_name = os.path.splitext(tab.title)[0]
            if len(short_name) > 22:
                short_name = short_name[:20] + "…"

            def _select(i: int = idx) -> None:
                self._on_select_tab(i)

            def _close(i: int = idx) -> None:
                self._on_close_tab(i)

            ctk.CTkButton(
                pill,
                text=short_name,
                command=_select,
                fg_color="transparent",
                hover_color=THEME.bg_hover,
                text_color=fg,
                font=ctk.CTkFont(
                    family="Segoe UI", size=12, weight="bold" if is_active else "normal"
                ),
                height=24,
                width=20,
                corner_radius=6,
            ).pack(side="left", padx=(4, 0), pady=2)

            ctk.CTkButton(
                pill,
                text="×",
                command=_close,
                fg_color="transparent",
                hover_color=THEME.danger,
                text_color=THEME.text_muted,
                font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
                height=22,
                width=22,
                corner_radius=6,
            ).pack(side="left", padx=(2, 4), pady=2)
