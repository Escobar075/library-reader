"""Componentes visuais reutilizáveis da interface Tkinter."""

import tkinter as tk
from tkinter import messagebox
from typing import Callable, Optional

from config import COMMAND_CATEGORIES, THEME


class Tooltip:
    """Exibe dicas flutuantes (tooltips) sobre widgets da interface."""

    def __init__(self, widget: tk.Widget) -> None:
        self._widget = widget
        self._tip_window: Optional[tk.Toplevel] = None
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
            background=THEME.note_bg,
            foreground="#000000",
            relief=tk.SOLID,
            borderwidth=1,
            font=("Segoe UI", 9),
            padx=6,
            pady=2,
        )
        label.pack()
        self._tip_window = tw

    def hide(self) -> None:
        if self._tip_window is not None:
            self._tip_window.destroy()
            self._tip_window = None
            self._current_text = ""


class NoteEditorDialog(tk.Toplevel):
    """Janela modal dedicada para criação, edição e exclusão de notas."""

    def __init__(
        self,
        parent: tk.Misc,
        initial_text: str = "",
        is_edit: bool = False,
        on_save: Optional[Callable[[str], None]] = None,
        on_delete: Optional[Callable[[], None]] = None,
    ) -> None:
        super().__init__(parent)
        self._on_save = on_save
        self._on_delete = on_delete

        self.title("Editar Nota" if is_edit else "Nova Nota")
        self.geometry("320x260")
        self.configure(bg=THEME.bg_surface)
        self.transient(parent)
        self.grab_set()

        self._text_box = tk.Text(
            self,
            bg=THEME.note_bg,
            fg="#111111",
            font=("Segoe UI", 10),
            padx=8,
            pady=8,
            wrap=tk.WORD,
        )
        self._text_box.insert("1.0", initial_text)
        self._text_box.pack(expand=True, fill=tk.BOTH, padx=12, pady=12)
        self._text_box.focus_set()

        btn_frame = tk.Frame(self, bg=THEME.bg_surface)
        btn_frame.pack(fill=tk.X, padx=12, pady=(0, 12))

        tk.Button(
            btn_frame,
            text="Salvar",
            command=self._handle_save,
            bg=THEME.success,
            fg=THEME.text_primary,
            relief="flat",
            font=("Segoe UI", 9, "bold"),
            width=10,
            cursor="hand2",
        ).pack(side=tk.LEFT)

        if is_edit and self._on_delete is not None:
            tk.Button(
                btn_frame,
                text="Excluir",
                command=self._handle_delete,
                bg=THEME.warning,
                fg=THEME.text_primary,
                relief="flat",
                font=("Segoe UI", 9, "bold"),
                width=10,
                cursor="hand2",
            ).pack(side=tk.RIGHT)

    def _handle_save(self) -> None:
        content = self._text_box.get("1.0", tk.END).strip()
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


class InBookSearchBar(tk.Frame):
    """Barra dedicada de busca textual interna no livro (acionada por Ctrl+F)."""

    def __init__(
        self,
        parent: tk.Misc,
        on_search: Callable[[str], None],
        on_prev: Callable[[], None],
        on_next: Callable[[], None],
        on_close: Callable[[], None],
    ) -> None:
        super().__init__(parent, bg=THEME.bg_surface, padx=10, pady=6)
        self._on_search = on_search
        self._on_close = on_close

        tk.Label(
            self,
            text="🔍 Buscar no livro:",
            bg=THEME.bg_surface,
            fg=THEME.text_secondary,
            font=("Segoe UI", 9),
        ).pack(side=tk.LEFT, padx=(0, 8))

        self.query_var = tk.StringVar()
        self.entry = tk.Entry(
            self,
            textvariable=self.query_var,
            bg=THEME.bg_input,
            fg=THEME.text_primary,
            insertbackground=THEME.text_primary,
            borderwidth=0,
            width=28,
            font=("Segoe UI", 9),
        )
        self.entry.pack(side=tk.LEFT, ipady=3, padx=(0, 6))
        self.entry.bind("<Return>", lambda _e: self._on_search(self.query_var.get()))
        self.entry.bind("<Escape>", lambda _e: self._on_close())

        self._make_btn("Buscar", lambda: self._on_search(self.query_var.get())).pack(
            side=tk.LEFT, padx=2
        )
        self._make_btn("◀", on_prev).pack(side=tk.LEFT, padx=2)
        self._make_btn("▶", on_next).pack(side=tk.LEFT, padx=2)

        self.status_label = tk.Label(
            self,
            text="",
            bg=THEME.bg_surface,
            fg=THEME.text_muted,
            font=("Segoe UI", 8),
        )
        self.status_label.pack(side=tk.LEFT, padx=10)

        self._make_btn("✕", self._on_close, bg=THEME.danger).pack(side=tk.RIGHT)

    def _make_btn(
        self, text: str, command: Callable[[], None], bg: str = THEME.bg_hover
    ) -> tk.Button:
        return tk.Button(
            self,
            text=text,
            command=command,
            bg=bg,
            fg=THEME.text_primary,
            relief="flat",
            font=("Segoe UI", 8, "bold"),
            padx=8,
            pady=2,
            cursor="hand2",
        )

    def focus_input(self) -> None:
        self.entry.focus_set()
        self.entry.select_range(0, tk.END)

    def set_status(self, text: str) -> None:
        self.status_label.config(text=text)


class ShortcutsDialog(tk.Toplevel):
    """Janela modal pesquisável que lista todos os comandos e atalhos do sistema."""

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self.title("Todos os Comandos e Atalhos")
        self.geometry("600x640")
        self.minsize(500, 440)
        self.configure(bg=THEME.bg_surface)
        self.transient(parent)

        self._build_header()
        self._build_scrollable_body()
        self._build_footer()
        self._render_commands()

        self.bind("<Escape>", lambda _e: self.destroy())
        self._filter_entry.focus_set()

    def _build_header(self) -> None:
        header = tk.Frame(self, bg=THEME.bg_surface, padx=16, pady=12)
        header.pack(fill=tk.X)

        tk.Label(
            header,
            text="⌨️ Comandos do Library Reader",
            bg=THEME.bg_surface,
            fg=THEME.text_primary,
            font=("Segoe UI", 12, "bold"),
        ).pack(anchor="w")

        tk.Label(
            header,
            text="Consulte ou filtre abaixo todos os atalhos de teclado e ações de mouse.",
            bg=THEME.bg_surface,
            fg=THEME.text_muted,
            font=("Segoe UI", 8),
        ).pack(anchor="w", pady=(2, 8))

        self._filter_var = tk.StringVar()
        self._filter_var.trace_add("write", lambda *_a: self._render_commands())
        self._filter_entry = tk.Entry(
            header,
            textvariable=self._filter_var,
            bg=THEME.bg_input,
            fg=THEME.text_primary,
            insertbackground=THEME.text_primary,
            borderwidth=0,
            font=("Segoe UI", 9),
        )
        self._filter_entry.pack(fill=tk.X, ipady=5)

    def _build_scrollable_body(self) -> None:
        container = tk.Frame(self, bg=THEME.bg_main)
        container.pack(expand=True, fill=tk.BOTH, padx=16, pady=(0, 8))

        self._canvas = tk.Canvas(container, bg=THEME.bg_main, highlightthickness=0)
        scrollbar = tk.Scrollbar(
            container, orient=tk.VERTICAL, command=self._canvas.yview
        )
        self._canvas.configure(yscrollcommand=scrollbar.set)

        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self._canvas.pack(side=tk.LEFT, expand=True, fill=tk.BOTH)

        self._list_frame = tk.Frame(self._canvas, bg=THEME.bg_main, padx=12, pady=10)
        self._canvas_window = self._canvas.create_window(
            (0, 0), window=self._list_frame, anchor=tk.NW
        )

        self._list_frame.bind(
            "<Configure>",
            lambda _e: self._canvas.configure(scrollregion=self._canvas.bbox("all")),
        )
        self._canvas.bind(
            "<Configure>",
            lambda e: self._canvas.itemconfigure(self._canvas_window, width=e.width),
        )
        self.bind("<MouseWheel>", self._on_mousewheel)

    def _build_footer(self) -> None:
        footer = tk.Frame(self, bg=THEME.bg_surface, padx=16, pady=10)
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

    def _on_mousewheel(self, event: tk.Event) -> None:
        delta = -1 * (event.delta // 120) if event.delta else 0
        self._canvas.yview_scroll(delta, "units")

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
            tk.Label(
                self._list_frame,
                text=category.title.upper(),
                bg=THEME.bg_main,
                fg=THEME.accent_highlight,
                font=("Segoe UI", 8, "bold"),
            ).pack(anchor="w", pady=(10, 4))

            for item in matching_items:
                row = tk.Frame(self._list_frame, bg=THEME.bg_surface, padx=8, pady=6)
                row.pack(fill=tk.X, pady=2)

                tk.Label(
                    row,
                    text=item.keys,
                    bg=THEME.bg_hover,
                    fg=THEME.text_primary,
                    font=("Consolas", 9, "bold"),
                    padx=8,
                    pady=2,
                    width=24,
                    anchor="center",
                ).pack(side=tk.LEFT, padx=(0, 12))

                tk.Label(
                    row,
                    text=item.description,
                    bg=THEME.bg_surface,
                    fg=THEME.text_secondary,
                    font=("Segoe UI", 9),
                    anchor="w",
                    justify=tk.LEFT,
                ).pack(side=tk.LEFT, expand=True, fill=tk.X)

        if not rendered_any:
            tk.Label(
                self._list_frame,
                text="Nenhum comando encontrado para esse filtro.",
                bg=THEME.bg_main,
                fg=THEME.text_muted,
                font=("Segoe UI", 9, "italic"),
            ).pack(pady=24)

        self._canvas.yview_moveto(0)
