"""Serviço de exportação de notas organizadas por capítulo em Markdown (.md) ou Texto (.txt)."""

from collections import OrderedDict
from typing import List

from database import NoteRecord
from document_service import TocEntry


def resolve_chapter_for_page(page: int, toc_entries: List[TocEntry]) -> str:
    """Identifica o capítulo correspondente à página usando o sumário (TOC)."""
    current_chapter = "Sem Capítulo / Início"
    for entry in sorted(toc_entries, key=lambda e: e.page):
        if entry.page <= page:
            current_chapter = entry.title.strip() or current_chapter
        else:
            break
    return current_chapter


def format_notes_export(
    book_title: str,
    notes: List[NoteRecord],
    toc_entries: List[TocEntry],
    fmt: str = "md",
) -> str:
    """Agrupa as anotações por capítulo e formata em Markdown (.md) ou texto puro (.txt)."""
    grouped: "OrderedDict[str, List[NoteRecord]]" = OrderedDict()
    for note in sorted(notes, key=lambda n: (n.page, n.note_id)):
        chapter = resolve_chapter_for_page(note.page, toc_entries)
        grouped.setdefault(chapter, []).append(note)

    lines: List[str] = []
    if fmt.lower() == "txt":
        lines.append(f"NOTAS DE LEITURA — {book_title}")
        lines.append("=" * (len(lines[0])))
        lines.append("")
        for chapter, chapter_notes in grouped.items():
            lines.append(f"[{chapter}]")
            lines.append("-" * (len(chapter) + 2))
            for note in chapter_notes:
                lines.append(f"- Página {note.page + 1}: {note.content}")
            lines.append("")
        return "\n".join(lines).strip() + "\n"

    # Padrão: Markdown (.md)
    lines.append(f"# Notas de Leitura — {book_title}")
    lines.append("")
    for chapter, chapter_notes in grouped.items():
        lines.append(f"## {chapter}")
        lines.append("")
        for note in chapter_notes:
            body = note.content.replace("\n", "\n  ")
            lines.append(f"- **Página {note.page + 1}:** {body}")
        lines.append("")
    return "\n".join(lines).strip() + "\n"
