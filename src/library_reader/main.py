"""Ponto de entrada do pacote `library_reader` (CustomTkinter v7.0)."""

import customtkinter as ctk

from library_reader.logging_config import configure_logging
from library_reader.ui.app import LibraryReaderApp


def main() -> None:
    """Inicializa logs, tema escuro CustomTkinter e o controlador principal."""
    configure_logging()
    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("dark-blue")
    root = ctk.CTk()
    LibraryReaderApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
