"""Transformações de imagem puras (filtros de cor e cálculos de escala/spread)."""

from PIL import Image, ImageEnhance, ImageOps

from library_reader.domain.enums import ColorFilter, FitMode

_SEPIA_MATRIX: tuple[float, ...] = (
    0.393,
    0.769,
    0.189,
    0.0,
    0.349,
    0.686,
    0.168,
    0.0,
    0.272,
    0.534,
    0.131,
    0.0,
)


def apply_color_filter(image: Image.Image, color_filter: ColorFilter) -> Image.Image:
    """Aplica filtros leves de conforto visual (Noturno, Sépia, Alto Contraste)."""
    if color_filter == ColorFilter.NORMAL:
        return image
    if color_filter == ColorFilter.NIGHT:
        return ImageOps.invert(image)
    if color_filter == ColorFilter.SEPIA:
        return image.convert("RGB", _SEPIA_MATRIX)
    if color_filter == ColorFilter.HIGH_CONTRAST:
        return ImageEnhance.Contrast(image).enhance(1.6)
    return image


def compute_fit_ratio(
    image_width: int,
    image_height: int,
    canvas_width: int,
    canvas_height: int,
    fit_mode: FitMode,
) -> float:
    """Calcula a razão de escala para ajustar a página ao Canvas."""
    safe_w = max(canvas_width, 100)
    safe_h = max(canvas_height, 100)
    if fit_mode == FitMode.FIT_WIDTH:
        return safe_w / max(1, image_width)
    return min(safe_w / max(1, image_width), safe_h / max(1, image_height))


def merge_double_page_spread(
    first_img: Image.Image,
    first_index: int,
    second_img: Image.Image,
    second_index: int,
    oriental: bool,
) -> tuple[Image.Image, list[tuple[int, int, int, int]]]:
    """Combina duas páginas lado a lado respeitando sentido ocidental ou oriental."""
    total_w = first_img.width + second_img.width
    max_h = max(first_img.height, second_img.height)
    canvas_img = Image.new("RGB", (total_w, max_h))

    if oriental:
        canvas_img.paste(second_img, (0, 0))
        canvas_img.paste(first_img, (second_img.width, 0))
        raw_slots = [
            (second_index, 0, second_img.width, second_img.height),
            (first_index, second_img.width, first_img.width, first_img.height),
        ]
    else:
        canvas_img.paste(first_img, (0, 0))
        canvas_img.paste(second_img, (first_img.width, 0))
        raw_slots = [
            (first_index, 0, first_img.width, first_img.height),
            (second_index, first_img.width, second_img.width, second_img.height),
        ]
    return canvas_img, raw_slots
