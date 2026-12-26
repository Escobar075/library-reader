"""Ponto de entrada do pacote `library_reader`."""

import tkinter as tk

from library_reader.logging_config import configure_logging
from library_reader.ui.app import LibraryReaderApp


def main() -> None:
    """Inicializa logs, janela Tkinter e o controlador principal."""
    configure_logging()
    root = tk.Tk()
    LibraryReaderApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
