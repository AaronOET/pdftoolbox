# PDFGEARS

A collection of Python tools for working with PDF files.

> Distributed on PyPI as **pdfgears**; the importable package is `pdfgears`.

## Installation

```bash
pip install pdfgears
```

## Features

- **clrbmk**: Remove PDF bookmarks (outline entries) whose title consists only of Arabic numerals (e.g. "1", "2.", "10"), while preserving the links/destinations of the remaining bookmarks.
- **clrtail**: Remove the dot leaders and page numbers after 附件一、附件二… / 附錄一… in a PDF's table of contents, keeping the titles (參考文獻 keeps its leader and page number).
- **unboldtoc**: Remove bold from the entries of the 目錄 / 圖目錄 / 表目錄 pages of a Word-exported PDF, keeping dot leaders and page numbers in place and the page titles bold.

## Usage

### Command-line

```bash
# List all available commands
pdfgears-info

# Remove numeric-only bookmarks, overwriting the input (keeps a .bak backup)
clrbmk input.pdf

# Remove numeric-only bookmarks, writing to a new file
clrbmk input.pdf -o output.pdf

# Process every PDF matched by the shell glob
clrbmk *.pdf

# Clear TOC leaders/page numbers after 附件… / 附錄… (keeps a .bak backup)
clrtail input.pdf

# Only look at the TOC pages, and preview the changes first
clrtail input.pdf --pages 1-12 --dry-run

# Un-bold TOC / list-of-figures / list-of-tables entries (pages auto-detected; keeps a .bak backup)
unboldtoc input.pdf

# Give the TOC pages explicitly, and list every change
unboldtoc input.pdf --pages 13-18 -v
```

### Python API

```python
from pdfgears import clrbmk

# Remove numeric-only bookmarks from a PDF
clrbmk.remove_numeric_bookmarks("input.pdf", output_path="output.pdf")

from pdfgears import clrtail

# Clear TOC leaders/page numbers on pages 1-12; returns the number of lines cleaned
clrtail.clear_toc_tails("input.pdf", output_path="output.pdf", pages="1-12")

from pdfgears import unboldtoc

# Un-bold the TOC pages (auto-detected); returns the number of text runs changed
unboldtoc.unbold_toc("input.pdf", output_path="output.pdf")
```

## Notes

- `clrbmk`, `clrtail` and `unboldtoc` automatically create a `.bak` backup of the original file whenever it overwrites it in place (i.e. when `-o/--output` is omitted).
- `-o/--output` can only be used with a single `-i` input file.
