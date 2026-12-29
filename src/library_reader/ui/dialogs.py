"""Componentes e diálogos modernos em CustomTkinter."""

import tkinter as tk
from collections.abc import Callable
from tkinter import messagebox
from typing import Any

import customtkinter as ctk

from library_reader.config import COMMAND_CATEGORIES, THEME
from library_reader.domain.enums import HighlightColor


class Tooltip:
    """Exibe dicas flutuantes (tooltips) sobre widgets da interface."""

    def __init__(self, widget: tk.Widget) -> None:
        self._widget = widget
        self._tip_window: tk.Toplevel | None = None
        self._current_text: str = ""

    def show(self, text: str, root_x: int, root_y: int) -> None:
        if not text:
            self.hide()
            return
        if self._tip_window and self._current_text == text:
            self._tip_window.wm_geometry(f"+{root_x + 15}+{root_y + 10}")
            return

        self.hide()
        self._current_text = text
        tw = tk.Toplevel(self._widget)
        tw.wm_overrideredirect(True)
        tw.wm_geometry(f"+{root_x + 15}+{root_y + 10}")

        label = tk.Label(
            tw,
            text=text,
            justify=tk.LEFT,
            background=THEME.bg_surface,
            foreground=THEME.text_primary,
            relief=tk.SOLID,
            borderwidth=1,
            font=("Segoe UI", 9),
            padx=8,
            pady=4,
        )
        label.pack()
        self._tip_window = tw

    def hide(self) -> None:
        if self._tip_window is not None:
            self._tip_window.destroy()
            self._tip_window = None
            self._current_text = ""


class NoteEditorDialog(ctk.CTkToplevel):
    """Janela modal moderna para criação, edição e exclusão de notas."""

    def __init__(
        self,
        parent: Any,
        initial_text: str = "",
        is_edit: bool = False,
        on_save: Callable[[str], None] | None = None,
        on_delete: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(parent)
        self._on_save = on_save
        self._on_delete = on_delete

        self.title("Editar Nota" if is_edit else "Nova Nota")
        self.geometry("380x300")
        self.configure(fg_color=THEME.bg_surface)
        self.transient(parent)
        self.grab_set()

        self._text_box = ctk.CTkTextbox(
            self,
            fg_color=THEME.bg_input,
            text_color=THEME.text_primary,
            border_color="#2e2e38",
            border_width=1,
            corner_radius=8,
            font=ctk.CTkFont(family="Segoe UI", size=12),
            wrap="word",
        )
        self._text_box.insert("1.0", initial_text)
        self._text_box.pack(expand=True, fill="both", padx=14, pady=14)
        self._text_box.focus_set()

        btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        btn_frame.pack(fill="x", padx=14, pady=(0, 14))

        ctk.CTkButton(
            btn_frame,
            text="Salvar",
            command=self._handle_save,
            fg_color=THEME.success,
            hover_color="#388e3c",
            text_color=THEME.text_primary,
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            width=100,
            corner_radius=8,
        ).pack(side="left")

        if is_edit and self._on_delete is not None:
            ctk.CTkButton(
                btn_frame,
                text="Excluir",
                command=self._handle_delete,
                fg_color=THEME.danger,
                hover_color="#b71c1c",
                text_color=THEME.text_primary,
                font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
                width=100,
                corner_radius=8,
            ).pack(side="right")

        self.bind("<Escape>", lambda _e: self.destroy())

    def _handle_save(self) -> None:
        content = str(self._text_box.get("1.0", "end")).strip()
        if not content:
            messagebox.showwarning(
                "Nota Vazia", "Digite algum conteúdo antes de salvar.", parent=self
            )
            return
        if self._on_save:
            self._on_save(content)
        self.destroy()

    def _handle_delete(self) -> None:
        if messagebox.askyesno(
            "Excluir Nota", "Deseja apagar esta nota permanentemente?", parent=self
        ):
            if self._on_delete:
                self._on_delete()
            self.destroy()


class InBookSearchBar(ctk.CTkFrame):
    """Barra moderna de busca textual interna no livro (Ctrl+F)."""

    def __init__(
        self,
        parent: Any,
        on_search: Callable[[str], None],
        on_prev: Callable[[], None],
        on_next: Callable[[], None],
        on_close: Callable[[], None],
    ) -> None:
        super().__init__(parent, fg_color=THEME.bg_surface, corner_radius=0, height=40)
        self._on_search = on_search
        self._on_close = on_close

        ctk.CTkLabel(
            self,
            text="Buscar no livro:",
            text_color=THEME.text_secondary,
            font=ctk.CTkFont(family="Segoe UI", size=12),
        ).pack(side="left", padx=(12, 8), pady=6)

        self.query_var = tk.StringVar()
        self.entry = ctk.CTkEntry(
            self,
            textvariable=self.query_var,
            placeholder_text="Digite um termo...",
            fg_color=THEME.bg_input,
            border_color="#2e2e38",
            text_color=THEME.text_primary,
            width=240,
            height=28,
            corner_radius=6,
            font=ctk.CTkFont(family="Segoe UI", size=12),
        )
        self.entry.pack(side="left", padx=(0, 6), pady=6)
        self.entry.bind("<Return>", lambda _e: self._on_search(self.query_var.get()))
        self.entry.bind("<Escape>", lambda _e: self._on_close())

        self._make_btn("Buscar", lambda: self._on_search(self.query_var.get()), width=70).pack(
            side="left", padx=2
        )
        self._make_btn("◀", on_prev, width=32).pack(side="left", padx=2)
        self._make_btn("▶", on_next, width=32).pack(side="left", padx=2)

        self.status_label = ctk.CTkLabel(
            self,
            text="",
            text_color=THEME.text_muted,
            font=ctk.CTkFont(family="Segoe UI", size=11),
        )
        self.status_label.pack(side="left", padx=10)

        self._make_btn("×", self._on_close, fg_color=THEME.danger, width=32).pack(
            side="right", padx=(0, 12)
        )

    def _make_btn(
        self,
        text: str,
        command: Callable[[], None],
        fg_color: str = THEME.bg_hover,
        width: int = 36,
    ) -> ctk.CTkButton:
        return ctk.CTkButton(
            self,
            text=text,
            command=command,
            fg_color=fg_color,
            hover_color=THEME.accent_highlight,
            text_color=THEME.text_primary,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            width=width,
            height=28,
            corner_radius=6,
        )

    def focus_input(self) -> None:
        self.entry.focus_set()
        self.entry.select_range(0, "end")

    def set_status(self, text: str) -> None:
        self.status_label.configure(text=text)


class ShortcutsDialog(ctk.CTkToplevel):
    """Janela modal pesquisável (CustomTkinter) com todos os comandos e atalhos."""

    def __init__(self, parent: Any) -> None:
        super().__init__(parent)
        self.title("Todos os Comandos e Atalhos")
        self.geometry("640x660")
        self.minsize(520, 440)
        self.configure(fg_color=THEME.bg_surface)
        self.transient(parent)

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=18, pady=(14, 8))

        ctk.CTkLabel(
            header,
            text="Comandos do Library Reader",
            text_color=THEME.text_primary,
            font=ctk.CTkFont(family="Segoe UI", size=16, weight="bold"),
        ).pack(anchor="w")

        ctk.CTkLabel(
            header,
            text="Consulte ou filtre abaixo todos os atalhos de teclado e ações de mouse.",
            text_color=THEME.text_muted,
            font=ctk.CTkFont(family="Segoe UI", size=11),
        ).pack(anchor="w", pady=(2, 10))

        self._filter_var = tk.StringVar()
        self._filter_var.trace_add("write", lambda *_a: self._render_commands())
        self._filter_entry = ctk.CTkEntry(
            header,
            textvariable=self._filter_var,
            placeholder_text="Filtrar atalhos (ex.: zoom, abas, destaque, estante)...",
            fg_color=THEME.bg_input,
            border_color="#2e2e38",
            text_color=THEME.text_primary,
            height=34,
            corner_radius=8,
        )
        self._filter_entry.pack(fill="x")

        self._list_frame = ctk.CTkScrollableFrame(
            self,
            fg_color=THEME.bg_main,
            corner_radius=10,
            scrollbar_button_color="#2a2a35",
            scrollbar_button_hover_color=THEME.accent_highlight,
        )
        self._list_frame.pack(expand=True, fill="both", padx=18, pady=8)

        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.pack(fill="x", padx=18, pady=(4, 14))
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

        self._render_commands()
        self.bind("<Escape>", lambda _e: self.destroy())
        self._filter_entry.focus_set()

    def _render_commands(self) -> None:
        for child in self._list_frame.winfo_children():
            child.destroy()

        query = self._filter_var.get().strip().lower()
        rendered_any = False

        for category in COMMAND_CATEGORIES:
            matching_items = [
                item
                for item in category.items
                if not query
                or query in item.keys.lower()
                or query in item.description.lower()
                or query in category.title.lower()
            ]
            if not matching_items:
                continue

            rendered_any = True
            ctk.CTkLabel(
                self._list_frame,
                text=category.title.upper(),
                text_color=THEME.accent_highlight,
                font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            ).pack(anchor="w", padx=6, pady=(10, 4))

            for item in matching_items:
                row = ctk.CTkFrame(self._list_frame, fg_color=THEME.bg_surface, corner_radius=8)
                row.pack(fill="x", padx=4, pady=3)

                ctk.CTkLabel(
                    row,
                    text=item.keys,
                    fg_color=THEME.bg_hover,
                    text_color=THEME.text_primary,
                    corner_radius=6,
                    font=ctk.CTkFont(family="Consolas", size=11, weight="bold"),
                    width=205,
                    height=26,
                ).pack(side="left", padx=(8, 12), pady=6)

                ctk.CTkLabel(
                    row,
                    text=item.description,
                    text_color=THEME.text_secondary,
                    font=ctk.CTkFont(family="Segoe UI", size=12),
                    anchor="w",
                    justify="left",
                ).pack(side="left", expand=True, fill="x", padx=(0, 8), pady=6)

        if not rendered_any:
            ctk.CTkLabel(
                self._list_frame,
                text="Nenhum comando encontrado para esse filtro.",
                text_color=THEME.text_muted,
                font=ctk.CTkFont(family="Segoe UI", size=12, slant="italic"),
            ).pack(pady=24)


class SelectionPopover(ctk.CTkToplevel):
    """Menu flutuante moderno exibido no cursor após selecionar texto com Shift + Arrastar."""

    def __init__(
        self,
        parent: Any,
        root_x: int,
        root_y: int,
        on_copy: Callable[[], None],
        on_highlight: Callable[[HighlightColor], None],
        on_create_note: Callable[[], None],
    ) -> None:
        super().__init__(parent)
        self.wm_overrideredirect(True)
        self.configure(fg_color=THEME.accent_highlight)

        inner = ctk.CTkFrame(self, fg_color=THEME.bg_surface, corner_radius=8)
        inner.pack(padx=1, pady=1)

        def _wrap(action: Callable[[], None]) -> Callable[[], None]:
            def _run() -> None:
                self.destroy()
                action()

            return _run

        ctk.CTkButton(
            inner,
            text="Copiar",
            command=_wrap(on_copy),
            fg_color=THEME.bg_hover,
            hover_color=THEME.accent_highlight,
            text_color=THEME.text_primary,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            height=26,
            width=64,
            corner_radius=6,
        ).pack(side="left", padx=(6, 4), pady=5)

        for color in HighlightColor:
            def _pick(c: HighlightColor = color) -> None:
                self.destroy()
                on_highlight(c)

            ctk.CTkButton(
                inner,
                text="",
                command=_pick,
                fg_color=color.hex_fill,
                hover_color=color.hex_outline,
                width=20,
                height=20,
                corner_radius=10,
            ).pack(side="left", padx=3, pady=5)

        ctk.CTkButton(
            inner,
            text="Nota",
            command=_wrap(on_create_note),
            fg_color=THEME.accent,
            hover_color=THEME.accent_highlight,
            text_color=THEME.text_primary,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            height=26,
            width=58,
            corner_radius=6,
        ).pack(side="left", padx=(4, 6), pady=5)

        self.wm_geometry(f"+{root_x + 8}+{max(0, root_y - 46)}")
        self.bind("<Escape>", lambda _e: self.destroy())
        self.bind("<FocusOut>", lambda _e: self.destroy())
        self.lift()
        self.focus_force()
