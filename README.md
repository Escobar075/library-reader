# Library Reader v4

Leitor desktop de livros e quadrinhos digitais (**PDF, EPUB, MOBI, CBZ e CBR**) construído em Python com **Tkinter** e **PyMuPDF**, sob princípios de **Clean Code**, portabilidade de dados e alta fluidez.

## Novidades da Versão v4

- **Filtros de Cor na Página (`I` / `K`):** Normal, Noturno (inversão), Sépia e Alto Contraste integrados ao cache LRU.
- **Modo Leitura Contínua (`V`):** Empilhamento vertical dinâmico com atualização automática de página ao rolar.
- **Indicadores Visuais de Progresso na Árvore:** Badges `✓` (concluído) e `[XX%]` (em andamento), além de filtro rápido (*Todos / Em Andamento / Concluídos / Favoritos*).
- **Identificação Portável (SHA-256 64KB + Caminho Relativo):** Progresso, favoritos, notas e preferências sobrevivem mesmo ao mover ou renomear pastas.
- **Seção "Continuar Lendo":** Lista rápida dos 5 títulos abertos mais recentemente no topo da barra lateral.
- **Exportação de Notas por Capítulo (`.md` / `.txt`):** Cruza anotações com o sumário (`TOC`) para gerar resumos estruturados.
- **Preferências Memorizadas por Livro ou Categoria:** Lembra automaticamente página dupla, sentido oriental, modo de ajuste, filtro de cor e modo contínuo.
- **Cópia Rápida de Texto (`Shift + Arrastar`):** Seleção retangular direto no Canvas copiando o texto para a área de transferência.
- **Renderização Progressiva:** Folheamento instantâneo em `BILINEAR` com refinamento automático em `LANCZOS` após 80 ms.

## Arquitetura do Projeto

- `main.py` — Controlador principal da interface gráfica e eventos.
- `config.py` — Constantes, enums (`FitMode`, `ColorFilter`, `LibraryFilter`), paleta de cores e catálogo de comandos.
- `database.py` — Repositório SQLite (`LibraryRepository`) com chaves portáveis, histórico recente e preferências por escopo.
- `document_service.py` — Serviço thread-safe (`DocumentService`) com filtros de cor, modo contínuo, extração de texto e renderização progressiva.
- `library_scanner.py` — Varredura assíncrona com badges de progresso e filtros de status.
- `notes_exporter.py` — Exportação de anotações agrupadas por capítulo em Markdown ou texto simples.
- `ui_components.py` — Componentes visuais (`Tooltip`, `NoteEditorDialog`, `InBookSearchBar`, `ShortcutsDialog`).
- `tests/test_library_reader.py` — Suíte de testes unitários com `pytest`.

## Instalação e Execução

```bash
python -m pip install -r requirements.txt
python main.py
```

## Testes e Build (.exe)

```bash
pytest -v
python -m PyInstaller --noconsole --onefile --collect-submodules fitz --name "LibraryReader" main.py
```
