"""Configuração centralizada de logging para o Library Reader."""

import logging
import os

from library_reader.config import APP_DATA_DIR


def configure_logging(level: int = logging.INFO) -> logging.Logger:
    """Configura logs em arquivo e console sem duplicar handlers."""
    logger = logging.getLogger("library_reader")
    if logger.handlers:
        return logger

    logger.setLevel(level)
    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)
    logger.addHandler(stream_handler)

    try:
        os.makedirs(APP_DATA_DIR, exist_ok=True)
        log_path = os.path.join(APP_DATA_DIR, "library_reader.log")
        file_handler = logging.FileHandler(log_path, encoding="utf-8")
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)
    except OSError:
        pass

    return logger
