#!/usr/bin/env python3
"""
clrtail - Remove the dot leaders and page numbers ("tails") from selected
table-of-contents lines in a PDF, keeping the titles.

Targeted lines start with 附件一/附件二/… or 附錄一/附錄二/…. Other lines,
such as 參考文獻, keep their dot leader and page number.
"""

import argparse
import re
import shutil
import sys
from pathlib import Path

import pymupdf

# Lines whose leader/page number should be removed
TITLE_RE = re.compile(r"^\s*(附件\s*[一二三四五六七八九十百]+|附錄\s*[一二三四五六七八九十百]+)")
# A dot leader (3+ dots); the page number may be on the same or a separate text line
LEADER_RE = re.compile(r"[.．…·‧•⋯]{3,}")
# A text line containing only (dots and) a page number such as 45, 附1-2, 結-6
PAGENO_RE = re.compile(r"^[\s.．…·‧•⋯]*[\w\-－]*\d+\s*$")


def parse_pages(spec, n):
    """Turn a 1-based page spec like "1-12" or "3,5" into sorted 0-based indices."""
    if not spec:
        return list(range(n))
    pages = set()
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            pages.update(range(int(a) - 1, int(b)))
        else:
            pages.add(int(part) - 1)
    return sorted(p for p in pages if 0 <= p < n)


def _iter_lines(page):
    """Yield (text, chars, bbox) for each visual line; chars = list of (c, Rect)."""
    raw = page.get_text("rawdict")
    for block in raw["blocks"]:
        if block.get("type") != 0:
            continue
        for line in block["lines"]:
            chars = [
                (ch["c"], pymupdf.Rect(ch["bbox"]))
                for span in line["spans"]
                for ch in span["chars"]
            ]
            if chars:
                bbox = pymupdf.Rect(chars[0][1])
                for _, b in chars:
                    bbox |= b
                yield "".join(c for c, _ in chars), chars, bbox


def _leader_rect(text, chars):
    """Rect covering from the first char of the dot leader to the end of the line."""
    m = LEADER_RE.search(text)
    if not m:
        return None
    r = pymupdf.Rect(chars[m.start()][1])
    for _, b in chars[m.start():]:
        r |= b
    return r


def find_toc_tails(page):
    """
    Find targeted TOC lines on a page.

    Returns:
        A list of (text, Rect) tuples: the matched line text (plus any page
        number found as a separate line on the same row) and the area to clear.
    """
    lines = list(_iter_lines(page))
    hits = []
    for i, (text, chars, line_box) in enumerate(lines):
        if not TITLE_RE.match(text):
            continue
        r = _leader_rect(text, chars)
        if r is None:
            continue
        # Page number extracted as a separate line on the same row (right side)
        for j, (t2, _, b2) in enumerate(lines):
            if j == i:
                continue
            same_row = min(line_box.y1, b2.y1) - max(line_box.y0, b2.y0) > 0.5 * line_box.height
            if same_row and b2.x0 >= r.x0 - 1 and PAGENO_RE.match(t2):
                r |= b2
                text = f"{text} {t2}"
        hits.append((text, r))
    return hits


def clear_toc_tails(input_path, output_path=None, pages=None, dry_run=False, pad=0.5):
    """
    Remove dot leaders and page numbers after 附件… / 附錄… TOC lines.

    Only text under the cleared areas is removed; images and vector graphics
    are kept.

    Args:
        input_path: Path to the input PDF.
        output_path: Path to write the result to (defaults to overwriting
            `input_path`, keeping a `.bak` backup of the original).
        pages: 1-based page spec such as "1-12" or "3,5" (default: all pages).
        dry_run: Only report the lines that would be changed; write nothing.
        pad: Extra margin (pt) around each cleared area.

    Returns:
        The number of lines cleaned (or that would be cleaned, with dry_run).
    """
    input_path = Path(input_path)
    output_path = Path(output_path) if output_path else input_path

    doc = pymupdf.open(input_path)
    try:
        total = 0
        for pno in parse_pages(pages, len(doc)):
            page = doc[pno]
            hits = find_toc_tails(page)
            for text, r in hits:
                print(f"  p{pno + 1}: {text.strip()}")
                if not dry_run:
                    page.add_redact_annot(r + (-pad, -pad, pad, pad), fill=(1, 1, 1))
            if hits and not dry_run:
                page.apply_redactions(
                    images=pymupdf.PDF_REDACT_IMAGE_NONE,
                    graphics=getattr(pymupdf, "PDF_REDACT_LINE_ART_NONE", 0),
                )
            total += len(hits)

        if total == 0:
            print("  No matching TOC lines found.")
        if dry_run or total == 0:
            return total

        # Serialize before closing so the input file can be overwritten in place.
        data = doc.tobytes(garbage=3, deflate=True)
    finally:
        doc.close()

    if output_path == input_path:
        backup_path = input_path.with_suffix(input_path.suffix + ".bak")
        shutil.copy2(input_path, backup_path)
        print(f"  Backup saved to {backup_path}")

    output_path.write_bytes(data)
    print(f"  {total} line(s) cleaned -> {output_path}")
    return total


def main():
    parser = argparse.ArgumentParser(
        prog="clrtail",
        description="Remove dot leaders and page numbers after 附件… / 附錄… in a PDF's table of contents",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  clrtail input.pdf                    # Overwrite input.pdf, keep a .bak backup
  clrtail input.pdf -o output.pdf      # Write result to output.pdf
  clrtail input.pdf --pages 1-12       # Only look at pages 1-12
  clrtail *.pdf --dry-run              # List the lines that would be changed
        """,
    )
    parser.add_argument(
        "input",
        nargs="+",
        metavar="FILE",
        type=Path,
        help="One or more input PDF files (shell globs like *.pdf are expanded by the shell)",
    )
    parser.add_argument(
        "-o", "--output",
        type=Path,
        metavar="FILE",
        help="Output PDF path (only valid with a single input file; defaults to overwriting the input)",
    )
    parser.add_argument(
        "--pages",
        help="1-based pages to process, e.g. 1-12 or 3,5 (default: all)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Only list the lines that would be changed; write nothing",
    )
    parser.add_argument(
        "--pad",
        type=float,
        default=0.5,
        help="Extra margin (pt) around the removed area (default: 0.5)",
    )
    args = parser.parse_args()

    if args.output and len(args.input) > 1:
        print("Error: -o/--output can only be used with a single input file.", file=sys.stderr)
        sys.exit(2)

    exit_code = 0
    for input_path in args.input:
        if not input_path.is_file():
            print(f"Error: File not found: {input_path}", file=sys.stderr)
            exit_code = 1
            continue

        print(f"Processing: {input_path}")
        try:
            clear_toc_tails(input_path, args.output, pages=args.pages, dry_run=args.dry_run, pad=args.pad)
        except Exception as e:
            print(f"  Error: {e}", file=sys.stderr)
            exit_code = 1

    sys.exit(exit_code)


if __name__ == "__main__":
    main()
