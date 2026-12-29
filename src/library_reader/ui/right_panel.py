"""Painel lateral direito moderno (CustomTkinter) com CTkSegmentedButton."""

import tkinter as tk
from collections.abc import Callable
from typing import Any

import customtkinter as ctk

from library_reader.config import THEME
from library_reader.domain.models import (
    BookmarkRecord,
    HighlightRecord,
    NoteRecord,
    TocEntry,
)
from library_reader.ui.icons import IconProvider

_TAB_LABEL_TO_KEY = {
    "Notas": "notes",
    "Sumário": "toc",
    "Marc.": "bookmarks",
}
_TAB_KEY_TO_LABEL = {v: k for k, v in _TAB_LABEL_TO_KEY.items()}


class RightSidebarPanel(ctk.CTkFrame):
    """Gerencia as abas de Notas/Destaques, Sumário e Marcadores do livro aberto."""

    def __init__(
        self,
        parent: Any,
        icons: IconProvider,
        on_switch_tab: Callable[[str], None],
        on_select_note_page: Callable[[int], None],
        on_select_toc_page: Callable[[int], None],
        on_select_bookmark_page: Callable[[int], None],
        on_toggle_bookmark_current: Callable[[], None],
        on_export_notes: Callable[[], None],
    ) -> None:
        super().__init__(parent, fg_color=THEME.bg_side, width=300, corner_radius=0)
        self.pack_propagate(False)

        self._notes_index_map: list[int] = []
        self._toc_entries: list[TocEntry] = []
        self._bookmark_pages: list[int] = []

        self._segmented = ctk.CTkSegmentedButton(
            self,
            values=["Notas", "Sumário", "Marc."],
            command=lambda label: on_switch_tab(_TAB_LABEL_TO_KEY.get(label, "notes")),
            fg_color=THEME.bg_surface,
            selected_color=THEME.accent,
            selected_hover_color=THEME.accent_highlight,
            unselected_color=THEME.bg_surface,
            unselected_hover_color=THEME.bg_hover,
            text_color=THEME.text_primary,
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            corner_radius=8,
        )
        self._segmented.set("Notas")
        self._segmented.pack(fill="x", padx=10, pady=(10, 6))

        # Aba Notas e Destaques
        self.notes_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.notes_list = self._make_listbox(self.notes_frame)
        self.notes_list.bind(
            "<<ListboxSelect>>",
            lambda _e: self._handle_index_click(
                self.notes_list, self._notes_index_map, on_select_note_page
            ),
        )
        ctk.CTkButton(
            self.notes_frame,
            text="Exportar Obsidian (.md / .txt)",
            image=icons.get("export", THEME.text_primary, 14),
            compound="left",
            command=on_export_notes,
            fg_color=THEME.accent_highlight,
            hover_color="#005fa3",
            text_color=THEME.text_primary,
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            height=32,
            corner_radius=8,
        ).pack(fill="x", padx=10, pady=(0, 10))

        # Aba Sumário (TOC)
        self.toc_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.toc_list = self._make_listbox(self.toc_frame)
        self.toc_list.bind(
            "<<ListboxSelect>>",
            lambda _e: self._handle_toc_click(on_select_toc_page),
        )

        # Aba Marcadores (Bookmarks)
        self.bookmarks_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.bookmarks_list = self._make_listbox(self.bookmarks_frame)
        self.bookmarks_list.bind(
            "<<ListboxSelect>>",
            lambda _e: self._handle_index_click(
                self.bookmarks_list, self._bookmark_pages, on_select_bookmark_page
            ),
        )
        ctk.CTkButton(
            self.bookmarks_frame,
            text="Marcar / Desmarcar Página",
            image=icons.get("bookmark_filled", THEME.text_primary, 14),
            compound="left",
            command=on_toggle_bookmark_current,
            fg_color=THEME.accent,
            hover_color=THEME.accent_highlight,
            text_color=THEME.text_primary,
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            height=32,
            corner_radius=8,
        ).pack(fill="x", padx=10, pady=(0, 10))

    @staticmethod
    def _make_listbox(parent: Any) -> tk.Listbox:
        box = ctk.CTkFrame(
            parent, fg_color=THEME.bg_input, corner_radius=8, border_width=1, border_color="#1f1f28"
        )
        box.pack(expand=True, fill="both", padx=10, pady=(4, 8))
        lb = tk.Listbox(
            box,
            bg=THEME.bg_input,
            fg=THEME.text_primary,
            selectbackground=THEME.accent_highlight,
            selectforeground=THEME.text_primary,
            borderwidth=0,
            highlightthickness=0,
            font=("Segoe UI", 9),
        )
        lb.pack(expand=True, fill="both", padx=6, pady=6)
        return lb

    def show_tab(self, tab: str) -> None:
        for frame in (self.notes_frame, self.toc_frame, self.bookmarks_frame):
            frame.pack_forget()
        self._segmented.set(_TAB_KEY_TO_LABEL.get(tab, "Notas"))

        if tab == "notes":
            self.notes_frame.pack(expand=True, fill="both")
        elif tab == "toc":
            self.toc_frame.pack(expand=True, fill="both")
        else:
            self.bookmarks_frame.pack(expand=True, fill="both")

    def set_notes(
        self,
        notes: list[NoteRecord],
        highlights: list[HighlightRecord] | None = None,
    ) -> None:
        self.notes_list.delete(0, tk.END)
        self._notes_index_map = []
        combined = []
        for n in notes:
            combined.append(
                (n.page, f"[Nota] Pág {n.page + 1}: {n.content.replace(chr(10), ' ')[:24]}")
            )
        for h in highlights or []:
            preview = (h.text or "Destaque").replace("\n", " ")[:22]
            combined.append((h.page, f"[{h.color.label}] Pág {h.page + 1}: {preview}"))
        combined.sort(key=lambda item: item[0])

        if not combined:
            self.notes_list.insert(tk.END, "(Sem notas ou destaques)")
            return
        for page, label in combined:
            self.notes_list.insert(tk.END, label)
            self._notes_index_map.append(page)

    def set_toc(self, entries: list[TocEntry]) -> None:
        self.toc_list.delete(0, tk.END)
        self._toc_entries = []
        if not entries:
            self.toc_list.insert(tk.END, "(Sem sumário neste documento)")
            return
        self._toc_entries = entries
        for entry in entries:
            indent = "  " * max(0, entry.level - 1)
            self.toc_list.insert(tk.END, f"{indent}{entry.title} (p.{entry.page + 1})")

    def set_bookmarks(self, bookmarks: list[BookmarkRecord]) -> None:
        self.bookmarks_list.delete(0, tk.END)
        self._bookmark_pages = []
        if not bookmarks:
            self.bookmarks_list.insert(tk.END, "(Nenhum marcador salvo)")
            return
        for bm in bookmarks:
            self.bookmarks_list.insert(tk.END, f"Pág {bm.page + 1} — {bm.label}")
            self._bookmark_pages.append(bm.page)

    def clear(self) -> None:
        self.notes_list.delete(0, tk.END)
        self.toc_list.delete(0, tk.END)
        self.bookmarks_list.delete(0, tk.END)
        self._notes_index_map = []
        self._toc_entries = []
        self._bookmark_pages = []

    @staticmethod
    def _handle_index_click(
        listbox: tk.Listbox, index_map: list[int], callback: Callable[[int], None]
    ) -> None:
        sel = listbox.curselection()
        if sel and sel[0] < len(index_map):
            callback(index_map[sel[0]])

    def _handle_toc_click(self, callback: Callable[[int], None]) -> None:
        sel = self.toc_list.curselection()
        if sel and sel[0] < len(self._toc_entries):
            callback(self._toc_entries[sel[0]].page)
