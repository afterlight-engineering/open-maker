"""Reads one page of a PDF inside its box, on Windows: its words, and a picture of it. On a Mac ``pdf.js`` does that.

    python pdf.py <file> <page> <words> <picture> <answer>

It answers with the number of pages, or with "locked" or "unreadable", as the one for the Mac does.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pypdfium2

SIDE = 1500
WRONG_PASSWORD = 4  # FPDF_ERR_PASSWORD in fpdfview.h
MOST_WORDS = 1_000_000


def main(file: str, number: str, words: str, picture: str, answer: str) -> None:
    try:
        pdf = pypdfium2.PdfDocument(file)
    except pypdfium2.PdfiumError as exc:
        Path(answer).write_text("locked" if getattr(exc, "err_code", None) == WRONG_PASSWORD else "unreadable", encoding="utf-8")
        return
    if 1 <= int(number) <= len(pdf):
        page = pdf[int(number) - 1]
        Path(words).write_text(page.get_textpage().get_text_bounded()[:MOST_WORDS], encoding="utf-8", errors="replace")
        page.render(scale=SIDE / max(*page.get_size(), 1)).to_pil().convert("RGB").save(picture, format="JPEG", quality=80)
    Path(answer).write_text(str(len(pdf)) if len(pdf) else "unreadable", encoding="utf-8")


if __name__ == "__main__":
    main(*sys.argv[1:6])
