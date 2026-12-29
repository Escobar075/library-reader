"""Testes unitários da v7.0: geração vetorial de ícones e cache do IconProvider."""

from library_reader.ui.icons import SUPPORTED_ICONS, IconProvider, render_icon_image


def test_all_supported_vector_icons_render_as_rgba() -> None:
    for icon_name in SUPPORTED_ICONS:
        img = render_icon_image(icon_name, color="#00a8ff", size=18)
        assert img.mode == "RGBA"
        assert img.size == (18, 18)
        # Garante que há pixels não-transparentes desenhados no ícone
        alpha_band = img.getchannel("A")
        assert alpha_band.getbbox() is not None


def test_icon_provider_caches_instances() -> None:
    provider = IconProvider()
    first = provider.get("settings", "#ffffff", 16)
    second = provider.get("settings", "#ffffff", 16)
    other = provider.get("settings", "#007acc", 16)
    assert first is second
    assert first is not other
