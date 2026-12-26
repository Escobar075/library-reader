# Library Reader v6.0 (Bloco 3 — Estante Visual, Estatísticas e Backup JSON)

Leitor desktop de livros e quadrinhos digitais (**PDF, EPUB, MOBI, CBZ e CBR**) construído em Python com **Tkinter** e **PyMuPDF**, sob **Clean Code**, **SOLID** e Arquitetura em Camadas.

## Novidades da v6.0 (Bloco 3)

- **Estante Visual de Capas (`G` / botão Estante)**: alterna entre a visualização de leitura e uma grade visual de capas geradas em segundo plano com cache persistente em `~/.library_reader/thumbnails/`, exibindo badges de progresso e favoritos.
- **Estatísticas de Leitura (`S` / Estatísticas)**: nova tabela `reading_sessions` (migração `v4`) que registra automaticamente tempo ativo de leitura e páginas avançadas por sessão, calculando ritmo (páginas/hora), tempo total lido e estimativa de tempo restante para concluir o livro.
- **Backup e Restauração Portável em JSON**: exporta e restaura todo o estado do leitor (`books`, `progress`, `favorites`, `notes`, `highlights`, `bookmarks`, `book_preferences`, `recent_books` e `reading_sessions`) em um único arquivo `.json` com modo de mesclagem segura.
- **Pronto para CI/CD**: inclui workflow `ci.yml` (coloque em `.github/workflows/ci.yml`) executando `ruff`, `mypy` e `pytest`.

## Estrutura do Projeto

```text
library-reader/
├── main.py                              # Entry-point de conveniência
├── pyproject.toml                       # Metadados, pytest, ruff e mypy
├── requirements.txt
├── ci.yml                               # Pipeline GitHub Actions (ruff + mypy + pytest)
├── README.md
├── src/
│   └── library_reader/
│       ├── __init__.py
│       ├── config.py                    # Constantes, tema, caminhos de cache e atalhos
│       ├── logging_config.py            # Logging em console e arquivo
│       ├── main.py                      # Bootstrap da aplicação
│       ├── domain/
│       │   ├── enums.py                 # FitMode, ColorFilter, LibraryFilter, HighlightColor
│       │   ├── models.py                # Dataclasses imutáveis (inclui ReadingSessionRecord e BookStats)
│       │   └── protocols.py             # Contratos (DIP)
│       ├── infrastructure/
│       │   ├── fingerprint.py           # Hash SHA-256 (64 KB) + caminho relativo
│       │   ├── migrations.py            # Migrações versionadas v1 -> v4 (PRAGMA user_version)
│       │   └── repository.py            # LibraryRepository (SQLite)
│       ├── services/
│       │   ├── image_filters.py         # Filtros de cor e cálculo de fit/spread
│       │   ├── document_service.py      # Renderização thread-safe, LRU, reflow e TOC
│       │   ├── library_scanner.py       # Varredura com badges e filtros
│       │   ├── notes_exporter.py        # Exportação Obsidian (.md) e texto (.txt)
│       │   ├── thumbnail_service.py     # Geração assíncrona e cache em disco de capas
│       │   └── backup_service.py        # Exportação e restauração completa em JSON
│       └── ui/
│           ├── state.py                 # Estado consolidado + sessão ativa + pilha Alt+←/→
│           ├── canvas_controller.py     # Controlador dedicado do Canvas
│           ├── shelf_view.py            # Estante visual de capas (grade responsiva)
│           ├── stats_dialog.py          # Painel modal de Estatísticas de Leitura
│           ├── dialogs.py               # Tooltip, NoteEditor, InBookSearchBar, Shortcuts
│           ├── sidebar.py               # Barra lateral esquerda
│           ├── right_panel.py           # Painel direito (Notas, Sumário e Marcadores)
│           ├── status_bar.py            # Rodapé (Progresso, Ir para, Toast, Zoom)
│           └── app.py                   # Orquestrador enxuto (LibraryReaderApp)
└── tests/
    ├── test_repository.py
    ├── test_scanner_and_exporter.py
    ├── test_document_service.py
    ├── test_state_and_enums.py
    └── test_block3_services.py
```

## Instalação, Testes e Build (.exe)

```bash
python -m pip install -e ".[dev]"
pytest
ruff check src tests
mypy src
python main.py
python -m PyInstaller --noconsole --onefile --paths src --collect-submodules fitz --name "LibraryReader" main.py
```
