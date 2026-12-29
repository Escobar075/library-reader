"""Barra de status inferior moderna (CustomTkinter): progresso, salto, toast e zoom."""

from collections.abc import Callable
from typing import Any

import customtkinter as ctk

from library_reader.config import THEME


class FooterStatusBar(ctk.CTkFrame):
    """Exibe progresso de leitura, entrada de salto de página, modo ativo e notificações."""

    def __init__(
        self,
        parent: Any,
        on_jump_to_page: Callable[[str], None],
    ) -> None:
        super().__init__(parent, fg_color=THEME.bg_main, height=40, corner_radius=0)
        self._toast_job: str | None = None

        self.progress_bar = ctk.CTkProgressBar(
            self,
            height=4,
            corner_radius=0,
            fg_color="#25252d",
            progress_color=THEME.accent_highlight,
        )
        self.progress_bar.set(0.0)
        self.progress_bar.pack(side="top", fill="x")

        bar_row = ctk.CTkFrame(self, fg_color="transparent")
        bar_row.pack(fill="x", padx=12, pady=4)

        ctk.CTkLabel(
            bar_row,
            text="Ir para:",
            text_color=THEME.text_muted,
            font=ctk.CTkFont(family="Segoe UI", size=11),
        ).pack(side="left", padx=(0, 6))

        self.page_input = ctk.CTkEntry(
            bar_row,
            width=54,
            height=24,
            fg_color=THEME.bg_input,
            border_color="#2e2e38",
            border_width=1,
            text_color=THEME.text_primary,
            corner_radius=6,
            justify="center",
            font=ctk.CTkFont(family="Segoe UI", size=11),
        )
        self.page_input.pack(side="left")
        self.page_input.bind(
            "<Return>", lambda _e: on_jump_to_page(str(self.page_input.get()).strip())
        )

        self.mode_status_label = ctk.CTkLabel(
            bar_row,
            text="1 Pág | Ocidental | Ajustar Página | Normal",
            text_color=THEME.text_muted,
            font=ctk.CTkFont(family="Segoe UI", size=11),
        )
        self.mode_status_label.pack(side="left", padx=14)

        self.toast_label = ctk.CTkLabel(
            bar_row,
            text="",
            text_color=THEME.success,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
        )
        self.toast_label.pack(side="left", padx=8)

        self.page_label = ctk.CTkLabel(
            bar_row,
            text="0 / 0 (0.0%)",
            text_color=THEME.text_secondary,
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
        )
        self.page_label.pack(side="right")

        self.zoom_label = ctk.CTkLabel(
            bar_row,
            text="Zoom: 100%",
            text_color=THEME.text_muted,
            font=ctk.CTkFont(family="Segoe UI", size=11),
        )
        self.zoom_label.pack(side="right", padx=14)

    def clear_page_input(self) -> None:
        self.page_input.delete(0, "end")

    def show_toast(self, message: str, duration_ms: int = 2500) -> None:
        if self._toast_job is not None:
            self.after_cancel(self._toast_job)
        self.toast_label.configure(text=message)
        self._toast_job = str(
            self.after(duration_ms, lambda: self.toast_label.configure(text=""))
        )

    def update_status(
        self,
        mode_summary: str,
        zoom_scale: float,
        current_page_0based: int,
        total_pages: int,
    ) -> None:
        self.mode_status_label.configure(text=mode_summary)
        self.zoom_label.configure(text=f"Zoom: {int(round(zoom_scale * 100))}%")

        if total_pages > 0:
            current = current_page_0based + 1
            ratio = max(0.0, min(1.0, current / total_pages))
            self.page_label.configure(text=f"{current} / {total_pages} ({ratio * 100.0:.1f}%)")
            self.progress_bar.set(ratio)
        else:
            self.page_label.configure(text="0 / 0 (0.0%)")
            self.progress_bar.set(0.0)
