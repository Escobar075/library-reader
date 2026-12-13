"""Serviço responsável por varrer diretórios, categorias e cruzar progresso da biblioteca."""

import os
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Set, Tuple

from config import LibraryFilter, SUPPORTED_EXTENSIONS
from database import ProgressRecord


@dataclass
class TreeNodeData:
    """Representa um item (pasta ou livro) da árvore da biblioteca com metadados de leitura."""

    name: str
    full_path: str
    is_dir: bool
    is_favorite: bool = False
    progress_percent: Optional[int] = None
    is_completed: bool = False
    is_in_progress: bool = False
    children: List["TreeNodeData"] = field(default_factory=list)

    @property
    def display_label(self) -> str:
        if self.is_dir:
            return self.name
        badges: List[str] = []
        if self.is_favorite:
            badges.append("★")
        if self.is_completed:
            badges.append("✓")
        elif self.is_in_progress and self.progress_percent is not None:
            badges.append(f"[{self.progress_percent}%]")
        prefix = f"{' '.join(badges)} " if badges else ""
        return f"{prefix}{self.name}"


class LibraryScanner:
    """Escaneia pastas locais e filtra títulos por texto e status de leitura sem acoplamento à UI."""

    @staticmethod
    def is_supported_book(filename: str) -> bool:
        return filename.lower().endswith(SUPPORTED_EXTENSIONS)

    def list_categories(self, base_path: str) -> List[str]:
        categories = ["Tudo"]
        if not base_path or not os.path.isdir(base_path):
            return categories
        try:
            subdirs = sorted(
                entry
                for entry in os.listdir(base_path)
                if os.path.isdir(os.path.join(base_path, entry))
            )
            categories.extend(subdirs)
        except OSError:
            pass
        return categories

    def scan_directory(
        self,
        root_path: str,
        search_term: str = "",
        favorite_keys: Optional[Set[str]] = None,
        progress_map: Optional[Dict[str, ProgressRecord]] = None,
        key_resolver: Optional[Callable[[str], Optional[str]]] = None,
        library_filter: LibraryFilter = LibraryFilter.ALL,
    ) -> Tuple[List[TreeNodeData], int]:
        """Retorna a estrutura hierárquica filtrada e o total de livros encontrados."""
        normalized_query = search_term.strip().lower()
        favorites: Set[str] = set(favorite_keys) if favorite_keys else set()
        progress = progress_map or {}
        resolver = key_resolver or (lambda p: p)
        return self._scan_recursive(
            root_path, normalized_query, favorites, progress, resolver, library_filter
        )

    def _scan_recursive(
        self,
        current_path: str,
        query: str,
        favorites: Set[str],
        progress_map: Dict[str, ProgressRecord],
        key_resolver: Callable[[str], Optional[str]],
        library_filter: LibraryFilter,
    ) -> Tuple[List[TreeNodeData], int]:
        nodes: List[TreeNodeData] = []
        total_books = 0

        if not current_path or not os.path.isdir(current_path):
            return nodes, total_books

        try:
            entries = sorted(os.listdir(current_path))
        except PermissionError:
            return nodes, total_books

        prune_empty_dirs = bool(query) or library_filter != LibraryFilter.ALL

        for entry in entries:
            full_path = os.path.join(current_path, entry)
            if os.path.isdir(full_path):
                children, sub_count = self._scan_recursive(
                    full_path, query, favorites, progress_map, key_resolver, library_filter
                )
                if not prune_empty_dirs or sub_count > 0:
                    nodes.append(
                        TreeNodeData(
                            name=entry,
                            full_path=full_path,
                            is_dir=True,
                            children=children,
                        )
                    )
                    total_books += sub_count
            elif self.is_supported_book(entry):
                if query and query not in entry.lower():
                    continue

                book_key = key_resolver(full_path)
                is_fav = bool(book_key and book_key in favorites) or (full_path in favorites)
                prog = progress_map.get(book_key) if book_key else None
                if prog is None:
                    prog = progress_map.get(os.path.abspath(full_path))

                is_completed = prog.is_completed if prog else False
                is_in_progress = prog.is_in_progress if prog else False
                percent = prog.percent if prog else None

                if not self._matches_filter(
                    library_filter, is_fav, is_in_progress, is_completed
                ):
                    continue

                nodes.append(
                    TreeNodeData(
                        name=entry,
                        full_path=full_path,
                        is_dir=False,
                        is_favorite=is_fav,
                        progress_percent=percent,
                        is_completed=is_completed,
                        is_in_progress=is_in_progress,
                    )
                )
                total_books += 1

        return nodes, total_books

    @staticmethod
    def _matches_filter(
        library_filter: LibraryFilter,
        is_favorite: bool,
        is_in_progress: bool,
        is_completed: bool,
    ) -> bool:
        if library_filter == LibraryFilter.ALL:
            return True
        if library_filter == LibraryFilter.FAVORITES:
            return is_favorite
        if library_filter == LibraryFilter.IN_PROGRESS:
            return is_in_progress
        if library_filter == LibraryFilter.COMPLETED:
            return is_completed
        return True
