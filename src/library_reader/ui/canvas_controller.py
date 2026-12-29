"""Controlador dedicado do Canvas: renderização, pan, seleção, marca-texto, notas e busca."""

import tkinter as tk
from collections.abc import Callable
from typing import Any

import customtkinter as ctk
from PIL import ImageTk

from library_reader.config import RESIZE_DEBOUNCE_MS, THEME
from library_reader.domain.models import (
    HighlightRecord,
    NoteRecord,
    PageSlot,
    RenderMetrics,
)

SelectionRegion = tuple[int, tuple[float, float, float, float], str, float, float]


class CanvasController(ctk.CTkFrame):
    """Encapsula o Canvas de leitura com scrollbars CustomTkinter e tradução tela <-> PDF."""

    def __init__(
        self,
        parent: Any,
        on_resize: Callable[[], None],
        on_continuous_page_change: Callable[[int, float], None],
        on_extract_text: Callable[[int, tuple[float, float, float, float]], str],
        on_text_copied: Callable[[str], None],
        on_create_highlight: Callable[[int, tuple[float, float, float, float], str], None],
        on_delete_highlight_request: Callable[[HighlightRecord], None],
        on_create_note_request: Callable[[int, float, float], None],
        on_edit_note_request: Callable[[NoteRecord], None],
        is_document_open: Callable[[], bool],
        is_continuous_mode: Callable[[], bool],
        is_highlight_mode: Callable[[], bool],
        get_highlight_outline_color: Callable[[], str],
        on_selection_popover: Callable[[int, int, list[SelectionRegion]], None] | None = None,
    ) -> None:
        super().__init__(parent, fg_color=THEME.bg_main, corner_radius=0)
        self._on_resize = on_resize
        self._on_continuous_page_change = on_continuous_page_change
        self._on_extract_text = on_extract_text
        self._on_text_copied = on_text_copied
        self._on_create_highlight = on_create_highlight
        self._on_delete_highlight_request = on_delete_highlight_request
        self._on_create_note_request = on_create_note_request
        self._on_edit_note_request = on_edit_note_request
        self._is_document_open = is_document_open
        self._is_continuous_mode = is_continuous_mode
        self._is_highlight_mode = is_highlight_mode
        self._get_highlight_outline_color = get_highlight_outline_color
        self._on_selection_popover = on_selection_popover

        self._photo: ImageTk.PhotoImage | None = None
        self._last_metrics: RenderMetrics | None = None
        self._resize_job: str | None = None
        self._last_canvas_size: tuple[int, int] = (0, 0)
        self._drag_origin: dict[str, int] = {"x": 0, "y": 0}
        self._sel_origin: tuple[float, float] | None = None
        self._sel_rect_id: int | None = None
        self._sel_force_highlight: bool = False

        self.canvas = tk.Canvas(
            self,
            bg=THEME.bg_main,
            highlightthickness=0,
            yscrollcommand=self._on_yscroll,
        )
        self._v_scroll = ctk.CTkScrollbar(
            self,
            orientation="vertical",
            command=self.canvas.yview,
            fg_color=THEME.bg_main,
            button_color="#2a2a35",
            button_hover_color=THEME.accent_highlight,
        )
        self._h_scroll = ctk.CTkScrollbar(
            self,
            orientation="horizontal",
            command=self.canvas.xview,
            fg_color=THEME.bg_main,
            button_color="#2a2a35",
            button_hover_color=THEME.accent_highlight,
        )
        self.canvas.configure(xscrollcommand=self._h_scroll.set)

        self.canvas.grid(row=0, column=0, sticky="nsew")
        self._v_scroll.grid(row=0, column=1, sticky="ns")
        self._h_scroll.grid(row=1, column=0, sticky="ew")
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self._bind_events()

    def _bind_events(self) -> None:
        self.canvas.bind("<Configure>", self._on_configure)
        self.canvas.bind_all("<MouseWheel>", self._on_mousewheel)
        self.canvas.bind_all("<Button-4>", lambda _e: self.canvas.yview_scroll(-3, "units"))
        self.canvas.bind_all("<Button-5>", lambda _e: self.canvas.yview_scroll(3, "units"))

        self.canvas.bind("<Button-3>", self._on_right_click)
        self.canvas.bind("<ButtonPress-1>", self._on_drag_start)
        self.canvas.bind("<B1-Motion>", self._on_drag_motion)
        self.canvas.bind("<ButtonRelease-1>", lambda _e: self.canvas.config(cursor="hand2"))

        self.canvas.bind(
            "<Shift-ButtonPress-1>",
            lambda e: self._on_text_select_start(e, force_highlight=False),
        )
        self.canvas.bind("<Shift-B1-Motion>", self._on_text_select_motion)
        self.canvas.bind("<Shift-ButtonRelease-1>", self._on_text_select_end)

        self.canvas.bind(
            "<Control-Shift-ButtonPress-1>",
            lambda e: self._on_text_select_start(e, force_highlight=True),
        )
        self.canvas.bind("<Control-Shift-B1-Motion>", self._on_text_select_motion)
        self.canvas.bind("<Control-Shift-ButtonRelease-1>", self._on_text_select_end)

        self.canvas.bind("<Enter>", lambda _e: self.canvas.config(cursor="hand2"))

    @property
    def viewport_size(self) -> tuple[int, int]:
        return int(self.canvas.winfo_width()), int(self.canvas.winfo_height())

    @property
    def last_metrics(self) -> RenderMetrics | None:
        return self._last_metrics

    def focus_canvas(self) -> None:
        self.canvas.focus_set()

    def render(self, metrics: RenderMetrics) -> None:
        """Desenha a imagem composta no Canvas e atualiza a região de rolagem."""
        self._last_metrics = metrics
        self._photo = ImageTk.PhotoImage(metrics.image)
        self.canvas.delete("all")
        self.canvas.create_image(metrics.offset_x, 0, anchor=tk.NW, image=self._photo)
        self.canvas.config(scrollregion=self.canvas.bbox("all"))

    def clear(self) -> None:
        self._photo = None
        self._last_metrics = None
        self.canvas.delete("all")
        self.canvas.config(scrollregion=(0, 0, 0, 0))

    def reset_scroll(self, reset_x: bool = False) -> None:
        if reset_x:
            self.canvas.xview_moveto(0)
        self.canvas.yview_moveto(0)

    def clear_search_highlights(self) -> None:
        self.canvas.delete("search_highlight")

    def scroll_to_page_slot(self, target_page: int, offset_ratio: float = 0.0) -> None:
        if self._last_metrics is None or self._last_metrics.total_height <= 0:
            return
        for slot in self._last_metrics.slots:
            if slot.page_index == target_page:
                target_y = slot.y_start + (offset_ratio * slot.height)
                fraction = max(0.0, min(1.0, target_y / self._last_metrics.total_height))
                self.canvas.yview_moveto(fraction)
                return

    def draw_highlights(self, highlights: list[HighlightRecord]) -> None:
        """Desenha destaques coloridos persistentes clicáveis para remoção."""
        if self._last_metrics is None:
            return
        slots_by_page = {slot.page_index: slot for slot in self._last_metrics.slots}
        offset_x = self._last_metrics.offset_x
        for hl in highlights:
            slot = slots_by_page.get(hl.page)
            if slot is None:
                continue
            item_id = self.canvas.create_rectangle(
                offset_x + slot.x_start + (hl.x0 * slot.scale),
                slot.y_start + (hl.y0 * slot.scale),
                offset_x + slot.x_start + (hl.x1 * slot.scale),
                slot.y_start + (hl.y1 * slot.scale),
                fill=hl.color.hex_fill,
                stipple="gray50",
                outline=hl.color.hex_outline,
                width=1,
                tags="user_highlight",
            )

            def _on_hl_click(_e: tk.Event, record: HighlightRecord = hl) -> None:
                self._on_delete_highlight_request(record)

            self.canvas.tag_bind(item_id, "<Button-1>", _on_hl_click)

    def draw_notes(self, notes: list[NoteRecord]) -> None:
        """Desenha os pinos clicáveis das notas visíveis nas páginas atuais."""
        if self._last_metrics is None:
            return
        slots_by_page = {slot.page_index: slot for slot in self._last_metrics.slots}
        offset_x = self._last_metrics.offset_x
        for note in notes:
            slot = slots_by_page.get(note.page)
            if slot is None:
                continue
            nx = offset_x + slot.x_start + (note.rel_x * slot.width)
            ny = slot.y_start + (note.rel_y * slot.height)
            rect_id = self.canvas.create_rectangle(
                nx,
                ny,
                nx + 18,
                ny + 18,
                fill=THEME.note_pin,
                outline="#000000",
                width=1,
                tags="note_icon",
            )
            text_id = self.canvas.create_text(
                nx + 9, ny + 9, text="N", font=("Segoe UI", 9, "bold"), tags="note_icon"
            )

            def _on_note_click(_e: tk.Event, n: NoteRecord = note) -> None:
                self._on_edit_note_request(n)

            for item in (rect_id, text_id):
                self.canvas.tag_bind(item, "<Button-1>", _on_note_click)

    def draw_search_highlights(
        self, rects_by_page: dict[int, list[tuple[float, float, float, float]]]
    ) -> None:
        """Destaca retângulos de ocorrências de busca nas páginas visíveis."""
        if self._last_metrics is None:
            return
        self.canvas.delete("search_highlight")
        offset_x = self._last_metrics.offset_x
        for slot in self._last_metrics.slots:
            for x0, y0, x1, y1 in rects_by_page.get(slot.page_index, ()):
                self.canvas.create_rectangle(
                    offset_x + slot.x_start + (x0 * slot.scale),
                    slot.y_start + (y0 * slot.scale),
                    offset_x + slot.x_start + (x1 * slot.scale),
                    slot.y_start + (y1 * slot.scale),
                    fill="yellow",
                    stipple="gray50",
                    outline="orange",
                    width=2,
                    tags="search_highlight",
                )

    def _on_configure(self, event: tk.Event) -> None:
        new_size = (event.width, event.height)
        if (
            abs(new_size[0] - self._last_canvas_size[0]) <= 2
            and abs(new_size[1] - self._last_canvas_size[1]) <= 2
        ):
            return
        self._last_canvas_size = new_size
        if not self._is_document_open():
            return
        if self._resize_job is not None:
            self.after_cancel(self._resize_job)
        self._resize_job = str(self.after(RESIZE_DEBOUNCE_MS, self._on_resize))

    def _on_yscroll(self, first: float | str, last: float | str) -> None:
        self._v_scroll.set(first, last)
        if not self._is_continuous_mode() or self._last_metrics is None:
            return
        if not self._is_document_open() or self._last_metrics.total_height <= 0:
            return

        top_frac, bot_frac = float(first), float(last)
        mid_y = ((top_frac + bot_frac) / 2.0) * self._last_metrics.total_height

        for slot in self._last_metrics.slots:
            if slot.y_start <= mid_y <= (slot.y_start + slot.height):
                top_y = top_frac * self._last_metrics.total_height
                rel_in_slot = max(0.0, min(0.95, (top_y - slot.y_start) / max(1, slot.height)))
                self._on_continuous_page_change(slot.page_index, rel_in_slot)
                break

    def _on_mousewheel(self, event: tk.Event) -> None:
        delta = -1 * (event.delta // 120) if event.delta else 0
        self.canvas.yview_scroll(delta, "units")

    def _on_drag_start(self, event: tk.Event) -> None:
        self.canvas.config(cursor="hand1")
        self._drag_origin = {"x": event.x, "y": event.y}

    def _on_drag_motion(self, event: tk.Event) -> None:
        if not self._is_document_open():
            return
        dx = event.x - self._drag_origin["x"]
        dy = event.y - self._drag_origin["y"]
        self.canvas.xview_scroll(-dx, "units")
        self.canvas.yview_scroll(-dy, "units")
        self._drag_origin = {"x": event.x, "y": event.y}

    def _find_slot_at(self, canvas_x: float, canvas_y: float) -> PageSlot | None:
        if self._last_metrics is None:
            return None
        local_x = canvas_x - self._last_metrics.offset_x
        for slot in self._last_metrics.slots:
            if slot.x_start <= local_x <= (
                slot.x_start + slot.width
            ) and slot.y_start <= canvas_y <= (slot.y_start + slot.height):
                return slot
        return None

    def _on_right_click(self, event: tk.Event) -> None:
        if not self._is_document_open() or self._last_metrics is None:
            return
        cx, cy = self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)
        slot = self._find_slot_at(cx, cy)
        if slot is None:
            return
        local_x = cx - self._last_metrics.offset_x
        rel_x = (local_x - slot.x_start) / slot.width
        rel_y = (cy - slot.y_start) / slot.height
        self._on_create_note_request(slot.page_index, rel_x, rel_y)

    def _on_text_select_start(self, event: tk.Event, force_highlight: bool = False) -> None:
        if not self._is_document_open() or self._last_metrics is None:
            return
        self._sel_force_highlight = force_highlight
        self.canvas.config(cursor="crosshair")
        cx, cy = self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)
        self._sel_origin = (cx, cy)
        self.canvas.delete("text_selection")
        use_hl = force_highlight or self._is_highlight_mode()
        color = self._get_highlight_outline_color() if use_hl else THEME.selection_outline
        self._sel_rect_id = self.canvas.create_rectangle(
            cx,
            cy,
            cx,
            cy,
            outline=color,
            fill=color,
            stipple="gray25",
            width=2,
            tags="text_selection",
        )

    def _on_text_select_motion(self, event: tk.Event) -> None:
        if self._sel_origin is None or self._sel_rect_id is None:
            return
        self.canvas.coords(
            self._sel_rect_id,
            self._sel_origin[0],
            self._sel_origin[1],
            self.canvas.canvasx(event.x),
            self.canvas.canvasy(event.y),
        )

    def _on_text_select_end(self, event: tk.Event) -> None:
        self.canvas.config(cursor="hand2")
        if self._sel_origin is None or self._last_metrics is None:
            self.canvas.delete("text_selection")
            return
        x0, y0 = self._sel_origin
        x1, y1 = self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)
        should_highlight = self._sel_force_highlight or self._is_highlight_mode()
        self._sel_origin = None
        self._sel_rect_id = None
        self._sel_force_highlight = False
        self.canvas.delete("text_selection")

        sel_x0, sel_x1 = min(x0, x1), max(x0, x1)
        sel_y0, sel_y1 = min(y0, y1), max(y0, y1)
        if (sel_x1 - sel_x0) < 4 or (sel_y1 - sel_y0) < 4:
            return

        regions: list[SelectionRegion] = []
        offset_x = self._last_metrics.offset_x
        for slot in self._last_metrics.slots:
            sx0, sx1 = offset_x + slot.x_start, offset_x + slot.x_start + slot.width
            sy0, sy1 = slot.y_start, slot.y_start + slot.height
            ix0, iy0 = max(sel_x0, sx0), max(sel_y0, sy0)
            ix1, iy1 = min(sel_x1, sx1), min(sel_y1, sy1)
            if ix1 > ix0 and iy1 > iy0 and slot.scale > 0:
                rect = (
                    (ix0 - sx0) / slot.scale,
                    (iy0 - sy0) / slot.scale,
                    (ix1 - sx0) / slot.scale,
                    (iy1 - sy0) / slot.scale,
                )
                text = self._on_extract_text(slot.page_index, rect)
                rel_x = max(0.0, min(1.0, (ix0 - sx0) / max(1, slot.width)))
                rel_y = max(0.0, min(1.0, (iy0 - sy0) / max(1, slot.height)))
                regions.append((slot.page_index, rect, text, rel_x, rel_y))

        if not regions:
            return

        if should_highlight:
            for page_idx, rect, text, _rx, _ry in regions:
                self._on_create_highlight(page_idx, rect, text)
            return

        if self._on_selection_popover is not None:
            self._on_selection_popover(event.x_root, event.y_root, regions)
            return

        extracted = [text for _p, _r, text, _rx, _ry in regions if text]
        self._on_text_copied("\n".join(extracted).strip())
