"""Utilitários de identificação portável de arquivos (SHA-256 64 KB + caminho relativo)."""

import hashlib
import os

from library_reader.config import FINGERPRINT_CHUNK_BYTES


def compute_file_fingerprint(file_path: str) -> str | None:
    """Calcula um hash SHA-256 rápido dos primeiros 64 KB do arquivo."""
    if not file_path or not os.path.isfile(file_path):
        return None
    try:
        hasher = hashlib.sha256()
        with open(file_path, "rb") as stream:
            chunk = stream.read(FINGERPRINT_CHUNK_BYTES)
            hasher.update(chunk)
        return hasher.hexdigest()
    except OSError:
        return None


def compute_relative_path(abs_path: str, base_path: str) -> str:
    """Retorna o caminho relativo à pasta da biblioteca quando possível."""
    if base_path:
        try:
            rel = os.path.relpath(abs_path, base_path)
            if not rel.startswith(".."):
                return rel.replace("\\", "/")
        except ValueError:
            pass
    return os.path.basename(abs_path)
