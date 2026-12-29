"""Gerador de ícones vetoriais com antialiasing (supersampling 4x via Pillow)."""

from typing import Any

from PIL import Image, ImageDraw

try:
    import customtkinter as ctk
except ImportError:  # pragma: no cover
    ctk = None

SUPPORTED_ICONS: tuple[str, ...] = (
    "settings",
    "search",
    "palette",
    "highlighter",
    "shelf",
    "keyboard",
    "star_outline",
    "star_filled",
    "bookmark_outline",
    "bookmark_filled",
    "folder",
    "close",
    "stats",
    "export",
)


def _hex_to_rgba(hex_color: str, alpha: int = 255) -> tuple[int, int, int, int]:
    cleaned = hex_color.lstrip("#")
    if len(cleaned) != 6:
        return (255, 255, 255, alpha)
    return (
        int(cleaned[0:2], 16),
        int(cleaned[2:4], 16),
        int(cleaned[4:6], 16),
        alpha,
    )


def render_icon_image(name: str, color: str = "#ffffff", size: int = 18) -> Image.Image:
    """Desenha um ícone nítido em RGBA usando supersampling 4x + LANCZOS."""
    scale = 4
    s = max(8, size) * scale
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    fg = _hex_to_rgba(color)
    stroke = max(2, s // 11)
    pad = s // 6

    if name == "settings":
        # Engrenagem estilizada (anel + 4 dentes em cruz + ponto central)
        draw.ellipse((pad + 4, pad + 4, s - pad - 4, s - pad - 4), outline=fg, width=stroke)
        cx, cy = s // 2, s // 2
        draw.line((cx, pad - 4, cx, pad + 6), fill=fg, width=stroke)
        draw.line((cx, s - pad - 6, cx, s - pad + 4), fill=fg, width=stroke)
        draw.line((pad - 4, cy, pad + 6, cy), fill=fg, width=stroke)
        draw.line((s - pad - 6, cy, s - pad + 4, cy), fill=fg, width=stroke)
        r = s // 10
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=fg)
    elif name == "search":
        r_end = int(s * 0.66)
        draw.ellipse((pad, pad, r_end, r_end), outline=fg, width=stroke)
        draw.line((r_end - 4, r_end - 4, s - pad, s - pad), fill=fg, width=stroke + 2)
    elif name == "palette":
        draw.ellipse((pad, pad, s - pad, s - pad), outline=fg, width=stroke)
        dot = max(3, s // 13)
        for dx, dy in ((0.36, 0.36), (0.62, 0.36), (0.38, 0.62)):
            px, py = int(s * dx), int(s * dy)
            draw.ellipse((px - dot, py - dot, px + dot, py + dot), fill=fg)
    elif name == "highlighter":
        draw.line((pad + 4, s - pad - 4, s - pad - 4, pad + 4), fill=fg, width=stroke + 4)
        draw.line((pad, s - pad + 2, s - pad, s - pad + 2), fill=fg, width=stroke)
    elif name == "shelf":
        gap = s // 12
        mid = s // 2
        boxes = (
            (pad, pad, mid - gap // 2, mid - gap // 2),
            (mid + gap // 2, pad, s - pad, mid - gap // 2),
            (pad, mid + gap // 2, mid - gap // 2, s - pad),
            (mid + gap // 2, mid + gap // 2, s - pad, s - pad),
        )
        for box in boxes:
            draw.rounded_rectangle(box, radius=s // 14, outline=fg, width=stroke)
    elif name == "keyboard":
        draw.rounded_rectangle(
            (pad - 2, pad + 6, s - pad + 2, s - pad - 6),
            radius=s // 10,
            outline=fg,
            width=stroke,
        )
        y1, y2 = int(s * 0.44), int(s * 0.60)
        draw.line((pad + 8, y1, s - pad - 8, y1), fill=fg, width=max(2, stroke - 1))
        draw.line((pad + 12, y2, s - pad - 12, y2), fill=fg, width=max(2, stroke - 1))
    elif name in ("star_outline", "star_filled"):
        cx, cy = s // 2, s // 2
        pts = [
            (cx, pad - 2),
            (cx + s * 0.12, cy - s * 0.08),
            (s - pad + 2, cy - s * 0.06),
            (cx + s * 0.16, cy + s * 0.10),
            (cx + s * 0.24, s - pad + 2),
            (cx, cy + s * 0.20),
            (cx - s * 0.24, s - pad + 2),
            (cx - s * 0.16, cy + s * 0.10),
            (pad - 2, cy - s * 0.06),
            (cx - s * 0.12, cy - s * 0.08),
        ]
        if name == "star_filled":
            draw.polygon(pts, fill=fg)
        else:
            draw.polygon(pts, outline=fg)
            draw.line(pts + [pts[0]], fill=fg, width=max(2, stroke - 1))
    elif name in ("bookmark_outline", "bookmark_filled"):
        pts = [
            (pad + 6, pad),
            (s - pad - 6, pad),
            (s - pad - 6, s - pad),
            (s // 2, int(s * 0.68)),
            (pad + 6, s - pad),
        ]
        if name == "bookmark_filled":
            draw.polygon(pts, fill=fg)
        else:
            draw.line(pts + [pts[0]], fill=fg, width=stroke)
    elif name == "folder":
        draw.rounded_rectangle(
            (pad, pad + 8, s - pad, s - pad), radius=s // 12, outline=fg, width=stroke
        )
        draw.line((pad + 2, pad + 8, int(s * 0.45), pad + 8), fill=fg, width=stroke + 2)
    elif name == "close":
        draw.line((pad + 2, pad + 2, s - pad - 2, s - pad - 2), fill=fg, width=stroke)
        draw.line((s - pad - 2, pad + 2, pad + 2, s - pad - 2), fill=fg, width=stroke)
    elif name == "stats":
        base_y = s - pad
        draw.rectangle((pad, int(s * 0.52), pad + s // 7, base_y), fill=fg)
        draw.rectangle((s // 2 - s // 14, int(s * 0.30), s // 2 + s // 14, base_y), fill=fg)
        draw.rectangle((s - pad - s // 7, int(s * 0.18), s - pad, base_y), fill=fg)
    elif name == "export":
        draw.line((s // 2, s - pad - 8, s // 2, pad + 2), fill=fg, width=stroke)
        draw.line((s // 2, pad + 2, pad + 8, int(s * 0.38)), fill=fg, width=stroke)
        draw.line((s // 2, pad + 2, s - pad - 8, int(s * 0.38)), fill=fg, width=stroke)
        draw.line((pad, s - pad, s - pad, s - pad), fill=fg, width=stroke)
    else:
        draw.ellipse((pad, pad, s - pad, s - pad), outline=fg, width=stroke)

    return img.resize((size, size), Image.Resampling.LANCZOS)


class IconProvider:
    """Cacheia ícones como `CTkImage` para reutilização leve em toda a interface."""

    def __init__(self) -> None:
        self._cache: dict[tuple[str, str, int], Any] = {}

    def get(self, name: str, color: str = "#ffffff", size: int = 16) -> Any:
        key = (name, color, size)
        if key not in self._cache:
            pil_img = render_icon_image(name, color=color, size=size)
            if ctk is not None:
                self._cache[key] = ctk.CTkImage(
                    light_image=pil_img, dark_image=pil_img, size=(size, size)
                )
            else:
                self._cache[key] = pil_img
        return self._cache[key]
