"""Camada de infraestrutura: persistência SQLite, migrações e identificação portável."""

from library_reader.infrastructure.fingerprint import (
    compute_file_fingerprint,
    compute_relative_path,
)
from library_reader.infrastructure.migrations import (
    CURRENT_SCHEMA_VERSION,
    get_schema_version,
)
from library_reader.infrastructure.repository import LibraryRepository

__all__ = [
    "CURRENT_SCHEMA_VERSION",
    "LibraryRepository",
    "compute_file_fingerprint",
    "compute_relative_path",
    "get_schema_version",
]
