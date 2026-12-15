# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.4.1] - 2026-12-15

### Changed

- `clrtail` no longer clears the dot leader and page number after 參考文獻; only 附件… / 附錄… lines are cleaned.

## [0.4.0] - 2026-12-15

### Added

- `unboldtoc` CLI to remove bold from the entries of the 目錄 / 圖目錄 / 表目錄 pages of a Word-exported PDF, keeping dot leaders and page numbers in place and the page titles bold. Adds a `pikepdf` dependency.

## [0.3.0] - 2026-12-13

### Added

- `clrtail` CLI to remove the dot leaders and page numbers after 參考文獻 / 附件… / 附錄… in a PDF's table of contents, keeping the titles. Adds a `pymupdf` dependency.

## [0.2.0] - 2026-12-13

### Changed

- Renamed the `rmbmk` module and CLI command to `clrbmk` (`pdfgears.clrbmk`, `clrbmk input.pdf`).

## [0.1.2] - 2026-10-04

### Changed

- `rmbmk` now takes input files as positional arguments (`rmbmk input.pdf`); the `-i`/`--input` flag has been removed.

## [0.1.1] - 2026-08-05

### Added

- Recursive-glob example in `rmbmk --help`.

## [0.1.0] - 2026-07-07

### Added

- Initial `pdfgears` package.
- `rmbmk` CLI to remove numeric-only PDF bookmarks (outline entries) while preserving the rest of the outline.
- `pdfgears-info` / `describe` CLI to inspect PDF files.
- `pdfgears` umbrella CLI entry point.

[Unreleased]: https://github.com/AaronOET/pdftoolbox/compare/v0.4.1...HEAD
[0.4.1]: https://github.com/AaronOET/pdftoolbox/compare/v0.4.0...v0.4.1
[0.4.0]: https://github.com/AaronOET/pdftoolbox/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/AaronOET/pdftoolbox/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/AaronOET/pdftoolbox/compare/v0.1.2...v0.2.0
[0.1.2]: https://github.com/AaronOET/pdftoolbox/compare/v0.1.1...v0.1.2
[0.1.1]: https://github.com/AaronOET/pdftoolbox/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/AaronOET/pdftoolbox/releases/tag/v0.1.0
