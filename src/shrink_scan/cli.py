"""Command-line interface for shrink-scan."""

import argparse
import subprocess
import sys
import tarfile
from pathlib import Path

import pikepdf

from .core import Cleaning, shrink
from .encoder import build_encoder


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Recompress 1-bit CCITT scans with JBIG2. Lossless by default.",
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--setup", action="store_true", help="download and build jbig2enc, then exit"
    )
    group.add_argument(
        "--clean-cover",
        dest="cleaning",
        action="store_const",
        const=Cleaning.COVER,
        help="remove isolated black pixels from page 1 only",
    )
    group.add_argument(
        "--clean",
        dest="cleaning",
        action="store_const",
        const=Cleaning.ALL,
        help="remove isolated black pixels on all pages",
    )
    parser.set_defaults(cleaning=Cleaning.NONE)
    parser.add_argument("input", type=Path, nargs="?")
    parser.add_argument("output", type=Path, nargs="?")
    args = parser.parse_args()
    try:
        if args.setup:
            if args.input:
                parser.error("--setup takes no file arguments")
            print(f"Installed {build_encoder()}")
            return 0
        if not args.input or not args.output:
            parser.error("provide INPUT.pdf OUTPUT.pdf, or use --setup")
        result = shrink(args.input, args.output, args.cleaning)
    except (
        OSError,
        ValueError,
        RuntimeError,
        pikepdf.PdfError,
        pikepdf.PasswordError,
        subprocess.CalledProcessError,
        tarfile.TarError,
    ) as exc:
        print(f"shrink-scan: {exc}", file=sys.stderr)
        return 1
    print(
        f"{result.images} images: {result.before:,} -> {result.after:,} bytes "
        f"({1 - result.after / result.before:.1%} saved)"
    )
    return 0
