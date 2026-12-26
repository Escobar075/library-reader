"""Barra de status inferior: progresso, salto de página, modos, toast e zoom."""

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from library_reader.config import THEME


class FooterStatusBar(tk.Frame):
    """Exibe progresso de leitura, entrada de salto de página, modo ativo e notificações."""

    def __init__(
        self,
        parent: tk.Misc,
        on_jump_to_page: Callable[[str], None],
    ) -> None:
        super().__init__(parent, bg=THEME.bg_main, height=34)
        self._toast_job: str | None = None

        self.progress_bar = ttk.Progressbar(
            self,
            orient=tk.HORIZONTAL,
            mode="determinate",
            style="TProgressbar",
        )
        self.progress_bar.pack(side=tk.TOP, fill=tk.X)

        bar_row = tk.Frame(self, bg=THEME.bg_main)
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
        self.page_input.bind("<Return>", lambda _e: on_jump_to_page(self.page_input.get().strip()))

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

    def clear_page_input(self) -> None:
        self.page_input.delete(0, tk.END)

    def show_toast(self, message: str, duration_ms: int = 2500) -> None:
        if self._toast_job is not None:
            self.after_cancel(self._toast_job)
        self.toast_label.config(text=message)
        self._toast_job = self.after(duration_ms, lambda: self.toast_label.config(text=""))

    def update_status(
        self,
        mode_summary: str,
        zoom_scale: float,
        current_page_0based: int,
        total_pages: int,
    ) -> None:
        self.mode_status_label.config(text=mode_summary)
        self.zoom_label.config(text=f"Zoom: {int(round(zoom_scale * 100))}%")

        if total_pages > 0:
            current = current_page_0based + 1
            percent = (current / total_pages) * 100.0
            self.page_label.config(text=f"{current} / {total_pages} ({percent:.1f}%)")
            self.progress_bar["maximum"] = total_pages
            self.progress_bar["value"] = current
        else:
            self.page_label.config(text="0 / 0 (0.0%)")
            self.progress_bar["value"] = 0
