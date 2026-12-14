#!/usr/bin/env python3
"""
unboldtoc - Remove bold from the entries of the 目錄 (table of contents),
圖目錄 (list of figures) and 表目錄 (list of tables) pages of a Word-exported PDF.

    - 目錄 : 摘要 / Abstract / 第X章 / 參考文獻 / 附件X ... with their dot
             leaders and page numbers
    - 圖目錄 / 表目錄 : the 「圖」「表」 characters and numbers such as "2-1"

The page titles themselves (目錄 / 圖目錄 / 表目錄, large font) stay bold.

How it works
------------
Bold in these pages comes from two different mechanisms:
  A. Latin text, numbers and dot leaders are set in a *bold font*
     (e.g. TimesNewRomanPS-BoldMT). Each such run is re-encoded with the
     matching *regular* font that is already embedded in the PDF
     (TimesNewRomanPSMT). Where a regular glyph is narrower, a TJ spacing
     adjustment is added so the dot leaders and page numbers keep their exact
     original position.
  B. Chinese text (e.g. DFKaiShu) uses a *fake bold*: text render mode 1/2
     (stroke / fill + stroke). Those runs are switched to render mode 0.
In both cases the original state is restored right after the run, so nothing
else on the page changes.

Runs whose font size is >= title_size (default 18 pt) are treated as page
titles and left bold.

TOC pages are found automatically (header label 目‐n / 圖‐n / 表‐n, or the
title 目錄 / 圖目錄 / 表目錄 at the top of the page), or given with --pages.
"""

import argparse
import re
import shutil
import sys
from pathlib import Path

import pikepdf
import pymupdf
from pikepdf import Array, Name, String

from .clrtail import parse_pages

# A "number" run (used with numbers_only). Word often writes "2-1" as
# separate runs (" ", "2", "-", "1").
NUM_RE = re.compile(r"^[\d\s\-‐‑–.]+$")
TOC_TITLE_RE = re.compile(r"^[圖表]?目錄")
TOC_LABEL_RE = re.compile(r"^\s*[目圖表]\s*[‐\-–]\s*\d+\s*$")
SHOW_OPS = ("Tj", "TJ", "'", '"')


# ---------------------------------------------------------------- CMaps ----
def _hex_to_str(h):
    try:
        return bytes.fromhex(h).decode("utf-16-be")
    except (UnicodeDecodeError, ValueError):
        return ""


def parse_tounicode(font):
    """Return {code(int): unicode str} from a font's /ToUnicode CMap."""
    tu = font.get("/ToUnicode")
    if tu is None:
        return {}
    data = tu.read_bytes().decode("latin-1")
    m = {}
    for blk in re.findall(r"beginbfchar(.*?)endbfchar", data, re.S):
        for src, dst in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", blk):
            m[int(src, 16)] = _hex_to_str(dst)
    for blk in re.findall(r"beginbfrange(.*?)endbfrange", data, re.S):
        for lo, hi, rest in re.findall(
            r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*(\[[^\]]*\]|<[0-9A-Fa-f]+>)", blk
        ):
            lo, hi = int(lo, 16), int(hi, 16)
            if rest.startswith("["):
                for i, d in enumerate(re.findall(r"<([0-9A-Fa-f]+)>", rest)):
                    m[lo + i] = _hex_to_str(d)
            else:
                base = _hex_to_str(rest[1:-1])
                if base:
                    for i in range(hi - lo + 1):
                        m[lo + i] = base[:-1] + chr(ord(base[-1]) + i)
    return m


class FontCodec:
    """Decode / encode strings and look up glyph widths for one font."""

    def __init__(self, font):
        self.font = font
        self.base = str(font.get("/BaseFont", "")).lstrip("/")
        self.family = re.sub(r"^[A-Z]{6}\+", "", self.base)
        self.type0 = font.get("/Subtype") == Name.Type0
        self.nbytes = 2 if self.type0 else 1
        self._load_widths()

        self.to_uni = parse_tounicode(font)
        if not self.type0:   # simple font: WinAnsi fallback for unmapped codes
            for code in self.widths:
                self.to_uni.setdefault(code, bytes([code]).decode("cp1252", "replace"))

        self.from_uni = {}
        for code, u in sorted(self.to_uni.items()):
            if self.type0 and code == 0:          # GID 0 = .notdef (draws a box)
                continue
            if not self.type0 and self.widths.get(code, 0) <= 0:
                continue                           # glyph not in subset
            if len(u) == 1 and u not in self.from_uni:
                self.from_uni[u] = code

    def _load_widths(self):
        self.widths = {}
        if self.type0:
            desc = self.font.DescendantFonts[0]
            self.default_w = float(desc.get("/DW", 1000))
            w = list(desc.get("/W", []))
            i = 0
            while i < len(w):
                c = int(w[i])
                if isinstance(w[i + 1], pikepdf.Array):
                    for j, v in enumerate(w[i + 1]):
                        self.widths[c + j] = float(v)
                    i += 2
                else:
                    for cc in range(c, int(w[i + 1]) + 1):
                        self.widths[cc] = float(w[i + 2])
                    i += 3
        else:
            self.default_w = 0.0
            fc = int(self.font.get("/FirstChar", 0))
            for i, v in enumerate(self.font.get("/Widths", [])):
                self.widths[fc + i] = float(v)

    def width(self, code):
        return self.widths.get(code, self.default_w)

    @property
    def is_bold(self):
        return "bold" in self.family.lower()

    @property
    def regular_family(self):
        return re.sub(r"(?i)[-,]?bold", "", self.family)   # ...PS-BoldMT -> ...PSMT

    def codes(self, raw: bytes):
        n = self.nbytes
        return [int.from_bytes(raw[i:i + n], "big") for i in range(0, len(raw) - n + 1, n)]

    def decode(self, raw: bytes):
        return "".join(self.to_uni.get(c, "�") for c in self.codes(raw))

    def code_for(self, ch):
        code = self.from_uni.get(ch)
        if code is None and ch == "‐":             # U+2010 -> ASCII hyphen
            code = self.from_uni.get("-")
        return code


def convert_items(items, bold_c, reg_c):
    """Re-encode the strings of a TJ array from the bold font to the regular font.

    Returns new TJ items that draw the same text in the regular font and end at
    exactly the same position, or None if a glyph is missing. The width lost by
    narrower regular glyphs is carried across the whole array and inserted just
    before the dot leader (or at the end), so words stay intact and the leader
    and page number keep their position.
    """
    out, buf, pending = [], bytearray(), 0.0

    def flush():
        nonlocal buf
        if buf:
            out.append(String(bytes(buf)))
            buf = bytearray()

    for x in items:
        if not isinstance(x, String):              # existing kerning number
            flush()
            out.append(x)
            continue
        for code in bold_c.codes(bytes(x)):
            ch = bold_c.to_uni.get(code)
            if ch is None or len(ch) != 1:
                return None
            rc = reg_c.code_for(ch)
            if rc is None:
                return None
            if ch == "." and abs(pending) > 1e-6:  # leader starts: add the gap here
                flush()
                out.append(-pending)
                pending = 0.0
            buf += rc.to_bytes(reg_c.nbytes, "big")
            pending += bold_c.width(code) - reg_c.width(rc)
    flush()
    if abs(pending) > 1e-6:
        out.append(-pending)
    return out


# ------------------------------------------------------------ page logic ----
def find_toc_pages(pdf_path, max_scan=80):
    """Return 0-based indices of 目錄 / 圖目錄 / 表目錄 pages among the first `max_scan` pages."""
    hits = []
    with pymupdf.open(pdf_path) as doc:
        for i in range(min(max_scan, doc.page_count)):
            lines = [l.strip() for l in doc[i].get_text().splitlines() if l.strip()]
            label = lines[0] if lines else ""
            is_label = bool(TOC_LABEL_RE.match(label))
            head = "".join(lines[1:3] if is_label else lines[:2]).replace(" ", "")
            if is_label or TOC_TITLE_RE.search(head):
                hits.append(i)
    return hits


def process_page(pdf, page, cache, log, numbers_only=False, title_size=18.0):
    """Un-bold the text runs of one page in place; return the number of runs changed."""
    res = page.obj.get("/Resources")
    if res is None or "/Font" not in res:
        return 0
    codecs = {}
    for k, f in res.Font.items():
        key = f.objgen if f.is_indirect else id(f)
        if key not in cache:
            cache[key] = FontCodec(f)
        codecs[k] = cache[key]

    # bold font resource -> regular font resource of the same family
    regular_for = {}
    for k, c in codecs.items():
        if c.is_bold:
            same = [k2 for k2, c2 in codecs.items()
                    if not c2.is_bold and c2.family == c.regular_family]
            same.sort(key=lambda k2: codecs[k2].type0 != c.type0)   # prefer same type
            if same:
                regular_for[k] = same[0]

    new_ops, changed = [], 0
    font, size, tr = None, 0.0, 0
    stack = []

    for operands, op in pikepdf.parse_content_stream(page):
        name = str(op)
        if name == "q":
            stack.append((font, size, tr))
        elif name == "Q":
            if stack:
                font, size, tr = stack.pop()
        elif name == "Tf":
            font, size = str(operands[0]), float(operands[1])
        elif name == "Tr":
            tr = int(operands[0])

        if name not in SHOW_OPS or font not in codecs or size >= title_size:
            new_ops.append((operands, op))
            continue

        c = codecs[font]
        if name == "TJ":
            items = list(operands[0])
        elif name == '"':
            items = [operands[2]]
        else:
            items = [operands[0]]
        text = "".join(c.decode(bytes(x)) for x in items if isinstance(x, String))
        if not text.strip():                        # spaces only: leave alone
            new_ops.append((operands, op))
            continue
        if numbers_only and not (NUM_RE.match(text) or text.strip() in ("圖", "表")):
            new_ops.append((operands, op))
            continue

        pre, post, done = [], [], False
        show = (operands, op)

        # A. bold font -> regular font
        if font in regular_for:
            reg = regular_for[font]
            new_items = convert_items(items, c, codecs[reg])
            if new_items is not None:
                pre.append(([Name(reg), size], pikepdf.Operator("Tf")))
                post.append(([Name(font), size], pikepdf.Operator("Tf")))
                if name == '"':                       # aw ac string "
                    pre.append(([operands[0]], pikepdf.Operator("Tw")))
                    pre.append(([operands[1]], pikepdf.Operator("Tc")))
                    pre.append(([], pikepdf.Operator("T*")))
                elif name == "'":
                    pre.append(([], pikepdf.Operator("T*")))
                show = ([Array(new_items)], pikepdf.Operator("TJ"))
                done = True
                log.append(f"    font  '{text.strip()[:40]}'  {c.family} -> {codecs[reg].family}")
            else:
                log.append(f"    ! skipped '{text.strip()[:40]}' (glyph missing in regular font)")

        # B. fake bold (stroke / fill+stroke) -> fill only
        if tr in (1, 2):
            pre.append(([0], pikepdf.Operator("Tr")))
            post.append(([tr], pikepdf.Operator("Tr")))
            done = True
            log.append(f"    Tr{tr}->0 '{text.strip()[:40]}'")

        if done:
            new_ops.extend(pre + [show] + post)
            changed += 1
        else:
            new_ops.append((operands, op))

    if changed:
        page.obj.Contents = pdf.make_stream(pikepdf.unparse_content_stream(new_ops))
    return changed


def unbold_toc(input_path, output_path=None, pages=None, numbers_only=False,
               title_size=18.0, verbose=False):
    """
    Un-bold the entries of the 目錄 / 圖目錄 / 表目錄 pages of a PDF.

    Args:
        input_path: Path to the input PDF.
        output_path: Path to write the result to (defaults to overwriting
            `input_path`, keeping a `.bak` backup of the original).
        pages: 1-based page spec such as "13-18" or "13,14,18" (default:
            auto-detect the TOC pages).
        numbers_only: Only un-bold 圖/表 and their numbers.
        title_size: Runs at or above this font size (pt) are titles and stay bold.
        verbose: Print every change, not just skipped runs.

    Returns:
        The number of text runs changed. Nothing is written if it is 0.
    """
    input_path = Path(input_path)
    output_path = Path(output_path) if output_path else input_path

    with pikepdf.open(input_path, allow_overwriting_input=True) as pdf:
        page_list = (parse_pages(pages, len(pdf.pages)) if pages
                     else find_toc_pages(input_path))
        if not page_list:
            print("  No 目錄 / 圖目錄 / 表目錄 pages found; use --pages.")
            return 0
        print("  Pages:", ", ".join(str(p + 1) for p in page_list))

        cache, total = {}, 0
        for p in page_list:
            log = []
            n = process_page(pdf, pdf.pages[p], cache, log,
                             numbers_only=numbers_only, title_size=title_size)
            total += n
            print(f"  page {p + 1}: {n} run(s) un-bolded")
            for line in log:
                if verbose or line.lstrip().startswith("!"):
                    print(line)

        if total == 0:
            return 0

        if output_path == input_path:
            backup_path = input_path.with_suffix(input_path.suffix + ".bak")
            shutil.copy2(input_path, backup_path)
            print(f"  Backup saved to {backup_path}")

        pdf.save(output_path)

    print(f"  {total} run(s) changed -> {output_path}")
    return total


def main():
    parser = argparse.ArgumentParser(
        prog="unboldtoc",
        description="Un-bold the entries of 目錄 / 圖目錄 / 表目錄 pages in a PDF (titles stay bold)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  unboldtoc input.pdf                    # Overwrite input.pdf, keep a .bak backup
  unboldtoc input.pdf -o output.pdf      # Write result to output.pdf
  unboldtoc input.pdf --pages 13-18      # Process pages 13-18 instead of auto-detecting
  unboldtoc input.pdf --numbers-only     # Only un-bold 圖/表 and their numbers
  unboldtoc *.pdf -v                     # Process every PDF, listing every change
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
        help="1-based pages, e.g. 13-18 or 13,14,18 (default: auto-detect TOC pages)",
    )
    parser.add_argument(
        "--numbers-only",
        action="store_true",
        help="Only un-bold 圖/表 and their numbers",
    )
    parser.add_argument(
        "--title-size",
        type=float,
        default=18.0,
        help="Runs at or above this font size are titles and stay bold (default: 18)",
    )
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="List every change",
    )
    args = parser.parse_args()

    # Logged text can contain CJK or undecodable glyphs (U+FFFD) that a legacy
    # console code page such as cp950 cannot encode; don't let printing fail.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")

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
            unbold_toc(input_path, args.output, pages=args.pages,
                       numbers_only=args.numbers_only, title_size=args.title_size,
                       verbose=args.verbose)
        except Exception as e:
            print(f"  Error: {e}", file=sys.stderr)
            exit_code = 1

    sys.exit(exit_code)


if __name__ == "__main__":
    main()
