#!/usr/bin/env python3
"""Merge generated suiminhyou PDFs into one file."""

from __future__ import annotations

import argparse
from pathlib import Path

from pypdf import PdfReader, PdfWriter


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--input-dir",
        type=Path,
        required=True,
        help="Directory containing suiminhyou_*.pdf files",
    )
    p.add_argument(
        "--pattern",
        type=str,
        default="suiminhyou_*.pdf",
        help="Glob pattern for input files",
    )
    p.add_argument(
        "--output-pdf",
        type=Path,
        required=True,
        help="Merged output PDF path",
    )
    return p.parse_args()


def main() -> None:
    args = parse_args()
    files = sorted(args.input_dir.glob(args.pattern))
    if not files:
        raise SystemExit(f"No input files found: dir={args.input_dir} pattern={args.pattern}")

    writer = PdfWriter()
    for fp in files:
        writer.append(str(fp))

    args.output_pdf.parent.mkdir(parents=True, exist_ok=True)
    with args.output_pdf.open("wb") as f:
        writer.write(f)
    writer.close()

    pages = len(PdfReader(str(args.output_pdf)).pages)
    print(f"Merged {len(files)} files -> {args.output_pdf} ({pages} pages)")


if __name__ == "__main__":
    main()
