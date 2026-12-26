"""Estante Visual de Capas em grade rolável com carregamento assíncrono."""

import os
import threading
import tkinter as tk
from collections.abc import Callable

from PIL import Image, ImageTk

from library_reader.config import THEME
from library_reader.domain.models import TreeNodeData
from library_reader.services.thumbnail_service import ThumbnailService


class ShelfGridView(tk.Frame):
    """Exibe os livros da biblioteca em uma grade visual de capas com badges."""

    def __init__(
        self,
        parent: tk.Misc,
        thumbnail_service: ThumbnailService,
        on_open_book: Callable[[str], None],
        on_close_shelf: Callable[[], None],
    ) -> None:
        super().__init__(parent, bg=THEME.bg_main)
        self._thumb_service = thumbnail_service
        self._on_open_book = on_open_book
        self._photo_refs: list[ImageTk.PhotoImage] = []
        self._load_generation: int = 0

        header = tk.Frame(self, bg=THEME.bg_surface, padx=16, pady=10)
        header.pack(fill=tk.X)

        self._title_label = tk.Label(
            header,
            text="🖼️ Estante Visual de Capas",
            bg=THEME.bg_surface,
            fg=THEME.text_primary,
            font=("Segoe UI", 11, "bold"),
        )
        self._title_label.pack(side=tk.LEFT)

        tk.Button(
            header,
            text="Voltar ao Leitor (G / Esc)",
            command=on_close_shelf,
            bg=THEME.accent,
            fg=THEME.text_primary,
            relief="flat",
            font=("Segoe UI", 8, "bold"),
            padx=12,
            pady=4,
            cursor="hand2",
        ).pack(side=tk.RIGHT)

        container = tk.Frame(self, bg=THEME.bg_main)
        container.pack(expand=True, fill=tk.BOTH)

        self._canvas = tk.Canvas(container, bg=THEME.bg_main, highlightthickness=0)
        scrollbar = tk.Scrollbar(container, orient=tk.VERTICAL, command=self._canvas.yview)
        self._canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self._canvas.pack(side=tk.LEFT, expand=True, fill=tk.BOTH)

        self._grid_frame = tk.Frame(self._canvas, bg=THEME.bg_main, padx=16, pady=16)
        self._window_id = self._canvas.create_window((0, 0), window=self._grid_frame, anchor=tk.NW)
        self._grid_frame.bind(
            "<Configure>",
            lambda _e: self._canvas.configure(scrollregion=self._canvas.bbox("all")),
        )
        self._canvas.bind(
            "<Configure>",
            lambda e: self._canvas.itemconfigure(self._window_id, width=e.width),
        )
        self._canvas.bind("<MouseWheel>", self._on_mousewheel)

    def _on_mousewheel(self, event: tk.Event) -> None:
        delta = -1 * (event.delta // 120) if event.delta else 0
        self._canvas.yview_scroll(delta, "units")

    @staticmethod
    def _flatten_books(nodes: list[TreeNodeData]) -> list[TreeNodeData]:
        books: list[TreeNodeData] = []
        for node in nodes:
            if node.is_dir:
                books.extend(ShelfGridView._flatten_books(node.children))
            else:
                books.append(node)
        return books

    def load_books(self, nodes: list[TreeNodeData], max_items: int = 80) -> None:
        """Popula a grade com os livros filtrados e carrega capas em segundo plano."""
        self._load_generation += 1
        generation = self._load_generation

        for child in self._grid_frame.winfo_children():
            child.destroy()
        self._photo_refs.clear()

        books = self._flatten_books(nodes)[:max_items]
        self._title_label.config(text=f"🖼️ Estante Visual ({len(books)} títulos)")

        if not books:
            tk.Label(
                self._grid_frame,
                text="Nenhum livro encontrado na biblioteca/filtro atual.",
                bg=THEME.bg_main,
                fg=THEME.text_muted,
                font=("Segoe UI", 10, "italic"),
            ).pack(pady=40)
            return

        columns = max(2, min(5, max(1, self.winfo_width() // 185)))
        placeholders: list[tuple[TreeNodeData, tk.Label]] = []

        for idx, book in enumerate(books):
            row, col = divmod(idx, columns)
            card = tk.Frame(
                self._grid_frame,
                bg=THEME.bg_surface,
                padx=8,
                pady=8,
                width=165,
                height=265,
                cursor="hand2",
            )
            card.grid(row=row, column=col, padx=10, pady=10, sticky="n")
            card.grid_propagate(False)

            img_label = tk.Label(
                card,
                text="Carregando...",
                bg=THEME.bg_input,
                fg=THEME.text_muted,
                width=18,
                height=11,
                cursor="hand2",
            )
            img_label.pack(pady=(0, 6))

            badge_parts: list[str] = []
            if book.is_favorite:
                badge_parts.append("★")
            if book.is_completed:
                badge_parts.append("✓")
            elif book.is_in_progress and book.progress_percent is not None:
                badge_parts.append(f"{book.progress_percent}%")
            badge_str = f"[{' '.join(badge_parts)}] " if badge_parts else ""

            short_title = os.path.splitext(book.name)[0]
            if len(short_title) > 22:
                short_title = short_title[:20] + "…"

            title_lbl = tk.Label(
                card,
                text=f"{badge_str}{short_title}",
                bg=THEME.bg_surface,
                fg=THEME.text_primary,
                font=("Segoe UI", 8, "bold"),
                wraplength=148,
                justify=tk.CENTER,
                cursor="hand2",
            )
            title_lbl.pack(fill=tk.X)

            for widget in (card, img_label, title_lbl):
                widget.bind("<Button-1>", lambda _e, p=book.full_path: self._on_open_book(p))

            placeholders.append((book, img_label))

        def worker() -> None:
            for book, label in placeholders:
                if generation != self._load_generation:
                    return
                pil_img = self._thumb_service.get_thumbnail(book.full_path)
                self.after(
                    0,
                    lambda img=pil_img, lbl=label, gen=generation: self._apply_thumb(img, lbl, gen),
                )

        threading.Thread(target=worker, daemon=True, name="shelf-thumbs").start()

    def _apply_thumb(self, pil_img: Image.Image, label: tk.Label, generation: int) -> None:
        if generation != self._load_generation or not label.winfo_exists():
            return
        photo = ImageTk.PhotoImage(pil_img)
        self._photo_refs.append(photo)
        label.config(image=photo, text="", width=pil_img.width, height=pil_img.height)
