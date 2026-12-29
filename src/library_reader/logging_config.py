"""Configuração centralizada de logging para o Library Reader."""

import logging
import os

from library_reader.config import resolve_data_dir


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
        data_dir = resolve_data_dir()
        log_path = os.path.join(data_dir, "library_reader.log")
        file_handler = logging.FileHandler(log_path, encoding="utf-8")
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)
    except OSError:
        pass

    return logger
