"""Estante Visual de Capas moderna (CustomTkinter) com ordenação, filtro e paginação."""

import os
import threading
import tkinter as tk
from collections.abc import Callable
from typing import Any

import customtkinter as ctk
from PIL import Image

from library_reader.config import SHELF_PAGE_SIZE, THEME
from library_reader.domain.models import TreeNodeData
from library_reader.services.thumbnail_service import ThumbnailService

SHELF_SORT_OPTIONS: tuple[str, ...] = ("A–Z", "Progresso", "Favoritos")
SHELF_FORMAT_OPTIONS: tuple[str, ...] = ("Todos", "PDF", "EPUB", "CBZ/CBR", "MOBI")


def filter_and_sort_books(
    books: list[TreeNodeData],
    sort_by: str = "A–Z",
    format_filter: str = "Todos",
) -> list[TreeNodeData]:
    """Filtra por extensão e ordena os livros para exibição na Estante Visual."""
    fmt = format_filter.upper()
    if fmt == "PDF":
        filtered = [b for b in books if b.name.lower().endswith(".pdf")]
    elif fmt == "EPUB":
        filtered = [b for b in books if b.name.lower().endswith(".epub")]
    elif fmt == "CBZ/CBR":
        filtered = [b for b in books if b.name.lower().endswith((".cbz", ".cbr"))]
    elif fmt == "MOBI":
        filtered = [b for b in books if b.name.lower().endswith(".mobi")]
    else:
        filtered = list(books)

    if sort_by == "Progresso":
        return sorted(
            filtered,
            key=lambda b: (
                -(100 if b.is_completed else (b.progress_percent or 0)),
                b.name.lower(),
            ),
        )
    if sort_by == "Favoritos":
        return sorted(
            filtered,
            key=lambda b: (not b.is_favorite, b.name.lower()),
        )
    return sorted(filtered, key=lambda b: b.name.lower())


class ShelfGridView(ctk.CTkFrame):
    """Exibe os livros da biblioteca em uma grade visual moderna com rolagem suave."""

    def __init__(
        self,
        parent: Any,
        thumbnail_service: ThumbnailService,
        on_open_book: Callable[[str], None],
        on_close_shelf: Callable[[], None],
    ) -> None:
        super().__init__(parent, fg_color=THEME.bg_main, corner_radius=0)
        self._thumb_service = thumbnail_service
        self._on_open_book = on_open_book
        self._image_refs: list[Any] = []
        self._load_generation: int = 0
        self._all_books: list[TreeNodeData] = []
        self._visible_limit: int = SHELF_PAGE_SIZE

        header = ctk.CTkFrame(self, fg_color=THEME.bg_surface, corner_radius=0, height=48)
        header.pack(fill="x")

        self._title_label = ctk.CTkLabel(
            header,
            text="Estante Visual de Capas",
            text_color=THEME.text_primary,
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
        )
        self._title_label.pack(side="left", padx=16, pady=10)

        ctk.CTkButton(
            header,
            text="Voltar ao Leitor (G / Esc)",
            command=on_close_shelf,
            fg_color=THEME.accent,
            hover_color=THEME.accent_highlight,
            text_color=THEME.text_primary,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            height=28,
            corner_radius=8,
        ).pack(side="right", padx=16, pady=10)

        controls = ctk.CTkFrame(header, fg_color="transparent")
        controls.pack(side="right", padx=8)

        ctk.CTkLabel(
            controls,
            text="Formato:",
            text_color=THEME.text_muted,
            font=ctk.CTkFont(family="Segoe UI", size=11),
        ).pack(side="left", padx=(0, 6))

        self._format_combo = ctk.CTkOptionMenu(
            controls,
            values=list(SHELF_FORMAT_OPTIONS),
            command=lambda _v: self._on_controls_changed(),
            fg_color=THEME.bg_input,
            button_color=THEME.bg_hover,
            button_hover_color=THEME.accent_highlight,
            width=100,
            height=28,
            corner_radius=8,
        )
        self._format_combo.set("Todos")
        self._format_combo.pack(side="left", padx=(0, 12))

        ctk.CTkLabel(
            controls,
            text="Ordenar:",
            text_color=THEME.text_muted,
            font=ctk.CTkFont(family="Segoe UI", size=11),
        ).pack(side="left", padx=(0, 6))

        self._sort_combo = ctk.CTkOptionMenu(
            controls,
            values=list(SHELF_SORT_OPTIONS),
            command=lambda _v: self._on_controls_changed(),
            fg_color=THEME.bg_input,
            button_color=THEME.bg_hover,
            button_hover_color=THEME.accent_highlight,
            width=115,
            height=28,
            corner_radius=8,
        )
        self._sort_combo.set("A–Z")
        self._sort_combo.pack(side="left")

        self._grid_frame = ctk.CTkScrollableFrame(
            self,
            fg_color=THEME.bg_main,
            corner_radius=0,
            scrollbar_button_color="#2a2a35",
            scrollbar_button_hover_color=THEME.accent_highlight,
        )
        self._grid_frame.pack(expand=True, fill="both", padx=12, pady=12)

    @staticmethod
    def _flatten_books(nodes: list[TreeNodeData]) -> list[TreeNodeData]:
        books: list[TreeNodeData] = []
        for node in nodes:
            if node.is_dir:
                books.extend(ShelfGridView._flatten_books(node.children))
            else:
                books.append(node)
        return books

    def _on_controls_changed(self) -> None:
        self._visible_limit = SHELF_PAGE_SIZE
        self._render_current_books()

    def load_books(self, nodes: list[TreeNodeData]) -> None:
        """Recebe a árvore escaneada e renderiza a grade com paginação e filtros."""
        self._all_books = self._flatten_books(nodes)
        self._visible_limit = SHELF_PAGE_SIZE
        self._render_current_books()

    def _load_more(self) -> None:
        self._visible_limit += SHELF_PAGE_SIZE
        self._render_current_books()

    def _render_current_books(self) -> None:
        self._load_generation += 1
        generation = self._load_generation

        for child in self._grid_frame.winfo_children():
            child.destroy()
        self._image_refs.clear()

        filtered = filter_and_sort_books(
            self._all_books,
            sort_by=str(self._sort_combo.get()),
            format_filter=str(self._format_combo.get()),
        )
        visible = filtered[: self._visible_limit]
        self._title_label.configure(
            text=f"Estante Visual ({len(visible)} de {len(filtered)} títulos)"
        )

        if not visible:
            ctk.CTkLabel(
                self._grid_frame,
                text="Nenhum livro encontrado na biblioteca/filtro atual.",
                text_color=THEME.text_muted,
                font=ctk.CTkFont(family="Segoe UI", size=12, slant="italic"),
            ).pack(pady=40)
            return

        columns = max(2, min(5, max(1, int(self.winfo_width()) // 190)))
        placeholders: list[tuple[TreeNodeData, Any]] = []
        last_row = 0

        for idx, book in enumerate(visible):
            row, col = divmod(idx, columns)
            last_row = row
            card = ctk.CTkFrame(
                self._grid_frame,
                fg_color=THEME.bg_surface,
                border_color="#24242f",
                border_width=1,
                corner_radius=10,
                width=168,
                height=268,
                cursor="hand2",
            )
            card.grid(row=row, column=col, padx=10, pady=10, sticky="n")
            card.grid_propagate(False)

            img_label = ctk.CTkLabel(
                card,
                text="Carregando...",
                fg_color=THEME.bg_input,
                text_color=THEME.text_muted,
                width=140,
                height=200,
                corner_radius=6,
                cursor="hand2",
            )
            img_label.pack(pady=(10, 6))

            badge_parts: list[str] = []
            if book.is_favorite:
                badge_parts.append("★")
            if book.is_completed:
                badge_parts.append("✓")
            elif book.is_in_progress and book.progress_percent is not None:
                badge_parts.append(f"{book.progress_percent}%")
            badge_str = f"[{' '.join(badge_parts)}] " if badge_parts else ""

            short_title = os.path.splitext(book.name)[0]
            if len(short_title) > 20:
                short_title = short_title[:18] + "…"

            title_lbl = ctk.CTkLabel(
                card,
                text=f"{badge_str}{short_title}",
                text_color=THEME.text_primary,
                font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
                wraplength=150,
                justify="center",
                cursor="hand2",
            )
            title_lbl.pack(fill="x", padx=6)

            def _on_card_click(_e: tk.Event, p: str = book.full_path) -> None:
                self._on_open_book(p)

            for widget in (card, img_label, title_lbl):
                widget.bind("<Button-1>", _on_card_click)

            placeholders.append((book, img_label))

        if len(filtered) > len(visible):
            remaining = len(filtered) - len(visible)
            next_batch = min(SHELF_PAGE_SIZE, remaining)
            ctk.CTkButton(
                self._grid_frame,
                text=f"Carregar mais (+{next_batch} de {remaining} restantes)",
                command=self._load_more,
                fg_color=THEME.accent_highlight,
                hover_color="#005fa3",
                text_color=THEME.text_primary,
                font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
                height=34,
                corner_radius=8,
            ).grid(row=last_row + 1, column=0, columnspan=columns, pady=16)

        def worker() -> None:
            for book, label in placeholders:
                if generation != self._load_generation:
                    return
                pil_img = self._thumb_service.get_thumbnail(book.full_path)
                self.after(0, self._apply_thumb, pil_img, label, generation)

        threading.Thread(target=worker, daemon=True, name="shelf-thumbs").start()

    def _apply_thumb(self, pil_img: Image.Image, label: Any, generation: int) -> None:
        if generation != self._load_generation or not label.winfo_exists():
            return
        ctk_img = ctk.CTkImage(
            light_image=pil_img, dark_image=pil_img, size=(pil_img.width, pil_img.height)
        )
        self._image_refs.append(ctk_img)
        label.configure(image=ctk_img, text="")
