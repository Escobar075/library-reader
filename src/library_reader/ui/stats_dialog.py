"""Janela modal de Estatísticas de Leitura (livro atual + visão geral)."""

import tkinter as tk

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


class ReadingStatsDialog(tk.Toplevel):
    """Exibe métricas de tempo ativo, velocidade e estimativa de conclusão."""

    def __init__(
        self,
        parent: tk.Tk | tk.Toplevel,
        global_stats: GlobalReadingStats,
        book_title: str = "",
        book_stats: BookStats | None = None,
    ) -> None:
        super().__init__(parent)
        self.title("Estatísticas de Leitura")
        self.geometry("460x440")
        self.resizable(False, False)
        self.configure(bg=THEME.bg_surface)
        self.transient(parent)

        header = tk.Frame(self, bg=THEME.bg_surface, padx=18, pady=14)
        header.pack(fill=tk.X)
        tk.Label(
            header,
            text="📊 Estatísticas de Leitura",
            bg=THEME.bg_surface,
            fg=THEME.text_primary,
            font=("Segoe UI", 12, "bold"),
        ).pack(anchor="w")

        body = tk.Frame(self, bg=THEME.bg_main, padx=16, pady=12)
        body.pack(expand=True, fill=tk.BOTH, padx=14, pady=(0, 10))

        if book_stats is not None and book_title:
            self._add_section_title(body, f"LIVRO ATUAL — {book_title[:36]}")
            self._add_metric(body, "Tempo de leitura:", format_duration(book_stats.total_seconds))
            self._add_metric(body, "Sessões registradas:", str(book_stats.sessions_count))
            self._add_metric(body, "Páginas avançadas:", str(book_stats.total_pages_read))
            speed = (
                f"{book_stats.pages_per_hour:.1f} págs/hora"
                if book_stats.pages_per_hour > 0
                else "Calculando..."
            )
            self._add_metric(body, "Ritmo médio:", speed)
            eta = (
                format_duration(book_stats.estimated_remaining_seconds)
                if book_stats.estimated_remaining_seconds is not None
                else "—"
            )
            self._add_metric(body, "Estimativa restante:", eta)

        self._add_section_title(body, "BIBLIOTECA (GERAL)")
        self._add_metric(body, "Tempo total lido:", format_duration(global_stats.total_seconds))
        self._add_metric(body, "Sessões totais:", str(global_stats.sessions_count))
        self._add_metric(
            body,
            "Livros (Concluídos / Em andamento):",
            f"{global_stats.books_completed} / {global_stats.books_in_progress}",
        )
        self._add_metric(
            body,
            "Notas / Destaques / Marcadores:",
            (
                f"{global_stats.total_notes} / "
                f"{global_stats.total_highlights} / "
                f"{global_stats.total_bookmarks}"
            ),
        )

        footer = tk.Frame(self, bg=THEME.bg_surface, padx=14, pady=10)
        footer.pack(fill=tk.X)
        tk.Button(
            footer,
            text="Fechar (Esc)",
            command=self.destroy,
            bg=THEME.accent,
            fg=THEME.text_primary,
            relief="flat",
            font=("Segoe UI", 9, "bold"),
            padx=16,
            pady=6,
            cursor="hand2",
        ).pack(side=tk.RIGHT)

        self.bind("<Escape>", lambda _e: self.destroy())

    @staticmethod
    def _add_section_title(parent: tk.Misc, text: str) -> None:
        tk.Label(
            parent,
            text=text,
            bg=THEME.bg_main,
            fg=THEME.accent_highlight,
            font=("Segoe UI", 8, "bold"),
        ).pack(anchor="w", pady=(8, 4))

    @staticmethod
    def _add_metric(parent: tk.Misc, label: str, value: str) -> None:
        row = tk.Frame(parent, bg=THEME.bg_surface, padx=10, pady=5)
        row.pack(fill=tk.X, pady=2)
        tk.Label(
            row,
            text=label,
            bg=THEME.bg_surface,
            fg=THEME.text_secondary,
            font=("Segoe UI", 9),
        ).pack(side=tk.LEFT)
        tk.Label(
            row,
            text=value,
            bg=THEME.bg_surface,
            fg=THEME.text_primary,
            font=("Segoe UI", 9, "bold"),
        ).pack(side=tk.RIGHT)
