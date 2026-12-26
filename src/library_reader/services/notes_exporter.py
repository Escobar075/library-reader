"""Serviço de exportação de notas e marca-textos por capítulo (Markdown/Obsidian e TXT)."""

from collections import OrderedDict
from datetime import datetime, timezone
from typing import Union

from library_reader.domain.models import HighlightRecord, NoteRecord, TocEntry

AnnotationItem = Union[NoteRecord, HighlightRecord]


def resolve_chapter_for_page(page: int, toc_entries: list[TocEntry]) -> str:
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
    notes: list[NoteRecord],
    toc_entries: list[TocEntry],
    fmt: str = "md",
    highlights: list[HighlightRecord] | None = None,
    progress_percent: int | None = None,
    include_frontmatter: bool = True,
) -> str:
    """Agrupa notas e destaques por capítulo e formata em Markdown/Obsidian ou texto puro."""
    highlight_list = highlights or []
    combined: list[tuple[int, int, AnnotationItem]] = []
    for n in notes:
        combined.append((n.page, n.note_id, n))
    for h in highlight_list:
        combined.append((h.page, h.highlight_id, h))
    combined.sort(key=lambda entry: (entry[0], isinstance(entry[2], NoteRecord), entry[1]))

    grouped: OrderedDict[str, list[AnnotationItem]] = OrderedDict()
    for page, _item_id, item in combined:
        chapter = resolve_chapter_for_page(page, toc_entries)
        grouped.setdefault(chapter, []).append(item)

    if fmt.lower() == "txt":
        return _format_txt(book_title, grouped)
    return _format_markdown_obsidian(
        book_title,
        grouped,
        total_notes=len(notes),
        total_highlights=len(highlight_list),
        progress_percent=progress_percent,
        include_frontmatter=include_frontmatter,
    )


def _format_txt(book_title: str, grouped: "OrderedDict[str, list[AnnotationItem]]") -> str:
    header = f"NOTAS E DESTAQUES — {book_title}"
    lines: list[str] = [header, "=" * len(header), ""]
    for chapter, items in grouped.items():
        lines.append(f"[{chapter}]")
        lines.append("-" * (len(chapter) + 2))
        for item in items:
            if isinstance(item, HighlightRecord):
                excerpt = item.text or "(Área destacada sem texto extraível)"
                lines.append(f'- [Destaque {item.color.label}] Página {item.page + 1}: "{excerpt}"')
            else:
                lines.append(f"- Página {item.page + 1}: {item.content}")
        lines.append("")
    return "\n".join(lines).strip() + "\n"


def _format_markdown_obsidian(
    book_title: str,
    grouped: "OrderedDict[str, list[AnnotationItem]]",
    total_notes: int,
    total_highlights: int,
    progress_percent: int | None,
    include_frontmatter: bool,
) -> str:
    lines: list[str] = []
    if include_frontmatter:
        exported_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        safe_title = book_title.replace('"', "'")
        lines.extend(
            [
                "---",
                f'title: "{safe_title}"',
                "type: reading-notes",
                f"exported_at: {exported_date}",
                f"notes_count: {total_notes}",
                f"highlights_count: {total_highlights}",
            ]
        )
        if progress_percent is not None:
            lines.append(f"progress: {progress_percent}%")
        lines.extend(["tags:", "  - leitura", "  - library-reader", "---", ""])

    lines.extend([f"# Notas de Leitura — {book_title}", ""])

    for chapter, items in grouped.items():
        lines.append(f"## {chapter}")
        lines.append("")
        for item in items:
            if isinstance(item, HighlightRecord):
                excerpt = item.text or "(Área destacada sem texto extraível)"
                quoted = excerpt.replace("\n", "\n> ")
                lines.append(f"> [!quote] Página {item.page + 1} — Destaque ({item.color.label})")
                lines.append(f"> {quoted}")
                lines.append("")
            else:
                body = item.content.replace("\n", "\n  ")
                lines.append(f"- **Página {item.page + 1}:** {body}")
        if lines and lines[-1] != "":
            lines.append("")

    return "\n".join(lines).strip() + "\n"
