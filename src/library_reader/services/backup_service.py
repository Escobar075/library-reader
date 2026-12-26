"""Serviço de backup e restauração completa da biblioteca em JSON portável."""

import json
from typing import Any

from library_reader.domain.protocols import LibraryRepositoryProtocol


def export_backup_file(repo: LibraryRepositoryProtocol, target_path: str) -> dict[str, Any]:
    """Exporta todo o estado do banco SQLite para um arquivo JSON UTF-8."""
    snapshot = repo.export_snapshot()
    with open(target_path, "w", encoding="utf-8") as handle:
        json.dump(snapshot, handle, ensure_ascii=False, indent=2)
    return snapshot


def import_backup_file(
    repo: LibraryRepositoryProtocol, source_path: str, replace: bool = False
) -> dict[str, int]:
    """Importa um arquivo de backup JSON para o repositório (mesclando ou substituindo)."""
    with open(source_path, encoding="utf-8") as handle:
        payload = json.load(handle)
    if not isinstance(payload, dict):
        raise ValueError("Estrutura JSON inválida para backup do Library Reader.")
    return repo.import_snapshot(payload, replace=replace)
