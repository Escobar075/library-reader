"""Painel lateral direito com abas de Notas/Destaques, Sumário (TOC) e Marcadores."""

import tkinter as tk
from collections.abc import Callable

from library_reader.config import THEME
from library_reader.domain.models import (
    BookmarkRecord,
    HighlightRecord,
    NoteRecord,
    TocEntry,
)


class RightSidebarPanel(tk.Frame):
    """Gerencia as abas de Notas/Destaques, Sumário e Marcadores do livro aberto."""

    def __init__(
        self,
        parent: tk.Misc,
        on_switch_tab: Callable[[str], None],
        on_select_note_page: Callable[[int], None],
        on_select_toc_page: Callable[[int], None],
        on_select_bookmark_page: Callable[[int], None],
        on_toggle_bookmark_current: Callable[[], None],
        on_export_notes: Callable[[], None],
    ) -> None:
        super().__init__(parent, bg=THEME.bg_side, width=290)
        self.pack_propagate(False)

        self._notes_index_map: list[int] = []
        self._toc_entries: list[TocEntry] = []
        self._bookmark_pages: list[int] = []

        tab_bar = tk.Frame(self, bg=THEME.bg_side)
        tab_bar.pack(fill=tk.X, padx=8, pady=(8, 4))

        self.btn_tab_notes = self._make_tab_btn(tab_bar, "📝 Notas", lambda: on_switch_tab("notes"))
        self.btn_tab_toc = self._make_tab_btn(tab_bar, "📑 Sumário", lambda: on_switch_tab("toc"))
        self.btn_tab_bookmarks = self._make_tab_btn(
            tab_bar, "🔖 Marc.", lambda: on_switch_tab("bookmarks")
        )
        self.btn_tab_notes.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(0, 2))
        self.btn_tab_toc.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)
        self.btn_tab_bookmarks.pack(side=tk.RIGHT, expand=True, fill=tk.X, padx=(2, 0))

        # Aba Notas e Destaques
        self.notes_frame = tk.Frame(self, bg=THEME.bg_side)
        self.notes_list = tk.Listbox(
            self.notes_frame,
            bg=THEME.bg_input,
            fg=THEME.text_primary,
            borderwidth=0,
            highlightthickness=0,
            font=("Segoe UI", 9),
        )
        self.notes_list.pack(expand=True, fill=tk.BOTH, padx=8, pady=(8, 6))
        self.notes_list.bind(
            "<<ListboxSelect>>",
            lambda _e: self._handle_index_click(
                self.notes_list, self._notes_index_map, on_select_note_page
            ),
        )
        tk.Button(
            self.notes_frame,
            text="💾 Exportar Obsidian (.md / .txt)",
            command=on_export_notes,
            bg=THEME.accent_highlight,
            fg=THEME.text_primary,
            relief="flat",
            font=("Segoe UI", 8, "bold"),
            pady=6,
            cursor="hand2",
        ).pack(fill=tk.X, padx=8, pady=(0, 8))

        # Aba Sumário (TOC)
        self.toc_frame = tk.Frame(self, bg=THEME.bg_side)
        self.toc_list = tk.Listbox(
            self.toc_frame,
            bg=THEME.bg_input,
            fg=THEME.text_primary,
            borderwidth=0,
            highlightthickness=0,
            font=("Segoe UI", 9),
        )
        self.toc_list.pack(expand=True, fill=tk.BOTH, padx=8, pady=8)
        self.toc_list.bind(
            "<<ListboxSelect>>",
            lambda _e: self._handle_toc_click(on_select_toc_page),
        )

        # Aba Marcadores (Bookmarks)
        self.bookmarks_frame = tk.Frame(self, bg=THEME.bg_side)
        self.bookmarks_list = tk.Listbox(
            self.bookmarks_frame,
            bg=THEME.bg_input,
            fg=THEME.text_primary,
            borderwidth=0,
            highlightthickness=0,
            font=("Segoe UI", 9),
        )
        self.bookmarks_list.pack(expand=True, fill=tk.BOTH, padx=8, pady=(8, 6))
        self.bookmarks_list.bind(
            "<<ListboxSelect>>",
            lambda _e: self._handle_index_click(
                self.bookmarks_list, self._bookmark_pages, on_select_bookmark_page
            ),
        )
        tk.Button(
            self.bookmarks_frame,
            text="🔖 Marcar / Desmarcar Página (Ctrl+D)",
            command=on_toggle_bookmark_current,
            bg=THEME.accent,
            fg=THEME.text_primary,
            relief="flat",
            font=("Segoe UI", 8, "bold"),
            pady=6,
            cursor="hand2",
        ).pack(fill=tk.X, padx=8, pady=(0, 8))

    @staticmethod
    def _make_tab_btn(parent: tk.Misc, text: str, command: Callable[[], None]) -> tk.Button:
        return tk.Button(
            parent,
            text=text,
            command=command,
            bg=THEME.bg_surface,
            fg=THEME.text_secondary,
            relief="flat",
            font=("Segoe UI", 8, "bold"),
            pady=5,
            cursor="hand2",
        )

    def show_tab(self, tab: str) -> None:
        for frame in (self.notes_frame, self.toc_frame, self.bookmarks_frame):
            frame.pack_forget()
        for btn in (self.btn_tab_notes, self.btn_tab_toc, self.btn_tab_bookmarks):
            btn.config(bg=THEME.bg_surface, fg=THEME.text_secondary)

        if tab == "notes":
            self.notes_frame.pack(expand=True, fill=tk.BOTH)
            self.btn_tab_notes.config(bg=THEME.accent, fg=THEME.text_primary)
        elif tab == "toc":
            self.toc_frame.pack(expand=True, fill=tk.BOTH)
            self.btn_tab_toc.config(bg=THEME.accent, fg=THEME.text_primary)
        else:
            self.bookmarks_frame.pack(expand=True, fill=tk.BOTH)
            self.btn_tab_bookmarks.config(bg=THEME.accent, fg=THEME.text_primary)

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
                (n.page, f"📝 Pág {n.page + 1}: {n.content.replace(chr(10), ' ')[:24]}")
            )
        for h in highlights or []:
            preview = (h.text or "Destaque").replace("\n", " ")[:22]
            combined.append((h.page, f"🖍️ Pág {h.page + 1} ({h.color.label}): {preview}"))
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
            self.bookmarks_list.insert(tk.END, f"🔖 Pág {bm.page + 1} — {bm.label}")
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
