# Library Reader v7.0 (Interface Moderna CustomTkinter + Ícones Vetoriais + HiDPI)

Leitor desktop de livros e quadrinhos digitais (**PDF, EPUB, MOBI, CBZ e CBR**) construído em Python com **CustomTkinter** e **PyMuPDF**, sob **Clean Code**, **SOLID** e Arquitetura em Camadas.

## Novidades da v7.0

- **Migração completa da camada `ui/` para CustomTkinter:** mantendo `domain/`, `infrastructure/` e `services/` 100% intactos, a interface foi modernizada com cantos arredondados, superfícies escuras de alto contraste, `CTkScrollbar`, `CTkSegmentedButton`, `CTkProgressBar` e `CTkScrollableFrame`, preservando baixo consumo de memória.
- **Ícones vetoriais gerados com antialiasing (`ui/icons.py`):** ícones desenhados em alta resolução (supersampling 4x via Pillow) sem depender de emojis do sistema operacional.
- **Suporte real a HiDPI e Escala da Interface:** ajuste de escala de UI (`85%`, `100%`, `115%`, `125%`) direto no menu de Configurações, persistido no SQLite.
- **Build `.exe` atualizado:** `LibraryReader.spec` inclui automaticamente os temas e assets do `customtkinter` para o pipeline de Release no GitHub Actions.

## Instalação, Testes e Build (.exe)

```bash
python -m pip install -e ".[dev]"
ruff check src tests
mypy src
pytest
python main.py
pyinstaller --clean --noconfirm LibraryReader.spec
```
