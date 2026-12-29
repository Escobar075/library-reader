"""Janela modal moderna (CustomTkinter) de Estatísticas de Leitura."""

from typing import Any

import customtkinter as ctk

from library_reader.config import THEME
from library_reader.domain.models import BookStats, GlobalReadingStats


def format_duration(seconds: int) -> str:
    """Formata segundos em texto legível (ex.: 1h 25m, 14m, 45s)."""
    safe = max(0, int(seconds))
    hours, rem = divmod(safe, 3600)
    minutes, secs = divmod(rem, 60)
    if hours > 0:
        return f"{hours}h {minutes:02d}m"
    if minutes > 0:
        return f"{minutes}m {secs:02d}s"
    return f"{secs}s"


class ReadingStatsDialog(ctk.CTkToplevel):
    """Exibe métricas de tempo ativo, velocidade e estimativa de conclusão."""

    def __init__(
        self,
        parent: Any,
        global_stats: GlobalReadingStats,
        book_title: str = "",
        book_stats: BookStats | None = None,
    ) -> None:
        super().__init__(parent)
        self.title("Estatísticas de Leitura")
        self.geometry("480x490")
        self.resizable(False, False)
        self.configure(fg_color=THEME.bg_surface)
        self.transient(parent)

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=18, pady=(14, 8))
        ctk.CTkLabel(
            header,
            text="Estatísticas de Leitura",
            text_color=THEME.text_primary,
            font=ctk.CTkFont(family="Segoe UI", size=16, weight="bold"),
        ).pack(anchor="w")

        body = ctk.CTkFrame(self, fg_color=THEME.bg_main, corner_radius=10)
        body.pack(expand=True, fill="both", padx=16, pady=(0, 10))

        if book_stats is not None and book_title:
            self._add_section_title(body, f"LIVRO ATUAL — {book_title[:36]}")
            self._add_metric(body, "Tempo de leitura", format_duration(book_stats.total_seconds))
            self._add_metric(body, "Sessões registradas", str(book_stats.sessions_count))
            self._add_metric(body, "Páginas avançadas", str(book_stats.total_pages_read))
            speed = (
                f"{book_stats.pages_per_hour:.1f} págs/hora"
                if book_stats.pages_per_hour > 0
                else "Calculando..."
            )
            self._add_metric(body, "Ritmo médio", speed)
            eta = (
                format_duration(book_stats.estimated_remaining_seconds)
                if book_stats.estimated_remaining_seconds is not None
                else "—"
            )
            self._add_metric(body, "Estimativa restante", eta)

        self._add_section_title(body, "BIBLIOTECA (GERAL)")
        self._add_metric(body, "Tempo total lido", format_duration(global_stats.total_seconds))
        self._add_metric(body, "Sessões totais", str(global_stats.sessions_count))
        self._add_metric(
            body,
            "Livros (Concluídos / Em andamento)",
            f"{global_stats.books_completed} / {global_stats.books_in_progress}",
        )
        self._add_metric(
            body,
            "Notas / Destaques / Marcadores",
            (
                f"{global_stats.total_notes} / "
                f"{global_stats.total_highlights} / "
                f"{global_stats.total_bookmarks}"
            ),
        )

        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.pack(fill="x", padx=16, pady=(0, 14))
        ctk.CTkButton(
            footer,
            text="Fechar (Esc)",
            command=self.destroy,
            fg_color=THEME.accent,
            hover_color=THEME.accent_highlight,
            text_color=THEME.text_primary,
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            corner_radius=8,
        ).pack(side="right")

        self.bind("<Escape>", lambda _e: self.destroy())

    @staticmethod
    def _add_section_title(parent: Any, text: str) -> None:
        ctk.CTkLabel(
            parent,
            text=text,
            text_color=THEME.accent_highlight,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
        ).pack(anchor="w", padx=12, pady=(10, 4))

    @staticmethod
    def _add_metric(parent: Any, label: str, value: str) -> None:
        row = ctk.CTkFrame(parent, fg_color=THEME.bg_surface, corner_radius=6, height=30)
        row.pack(fill="x", padx=12, pady=3)
        ctk.CTkLabel(
            row,
            text=label,
            text_color=THEME.text_secondary,
            font=ctk.CTkFont(family="Segoe UI", size=12),
        ).pack(side="left", padx=10, pady=4)
        ctk.CTkLabel(
            row,
            text=value,
            text_color=THEME.text_primary,
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
        ).pack(side="right", padx=10, pady=4)
