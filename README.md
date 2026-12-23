# shrink-scan

Recompress 1-bit CCITT scans inside a PDF with JBIG2. The default preserves the pixels. The program keeps page geometry, skips unsuitable images and writes a new file only when smaller. No OCR, downsampling or symbol matching.

## Fedora quick start

With [uv](https://docs.astral.sh/uv/) installed, run these commands from the project directory.

```sh
uv sync --locked
sudo dnf install gcc-c++ leptonica-devel curl
uv run shrink-scan --setup
uv run shrink-scan input.pdf lossless.pdf
```

Skip the middle two commands if you already used the Bash version's setup or have the **encoder** `jbig2` on your PATH. Run setup as your normal user. It downloads [jbig2enc 0.32](https://github.com/agl/jbig2enc/releases/tag/0.32), checks the SHA-256 digest, and builds it locally with Leptonica. It installs a single executable at `${XDG_DATA_HOME:-$HOME/.local/share}/shrink-scan/jbig2-0.32`. The CLI looks there first, then on PATH.

Python dependencies are in `uv.lock`. After setup, `uv run --offline --locked shrink-scan input.pdf output.pdf` works without network access. The PDF stays on your machine. For use outside the project directory, you can also install the CLI with `uv tool install .`. That separate installation resolves dependencies from the package metadata.

## Choose a mode

Start each run from the original and choose a fresh destination. Existing files are never overwritten.

```sh
uv run shrink-scan input.pdf lossless.pdf
uv run shrink-scan --clean-cover input.pdf cover.pdf
uv run shrink-scan --clean input.pdf clean.pdf
```

| Mode | Example output | Saving | Trade-off |
|---|---:|---:|---|
| Default | 1,791,547 bytes | 48.8% | All 23 page images matched the original |
| `--clean-cover` | 1,629,501 bytes | 53.4% | Removes dots on page 1 only, skipping images shared with later pages |
| `--clean` | 1,455,307 bytes | 58.4% | Removes dots throughout, including the shading on a table |

The example was a 3,500,075-byte Ricoh scan of 23 A3 pages at 200 dpi, with one 3312 × 2339 CCITT Group 4 image per page. The scan is omitted from the project.

Cleaning removes black pixels surrounded by eight white neighbours. Check punctuation and dotted patterns before printing. Both cleaning modes are lossy.

## How it works

Use `pdfimages -list input.pdf` to check for `bpc 1` and `enc ccitt`. The CLI uses pikepdf and Pillow to decode eligible DeviceGray streams, optionally clean them, and pass a 1-bit PNG to `jbig2 -p` for generic-region encoding. It replaces each stream only if smaller. It skips masks, explicit Decode arrays and chained filters. PDFs with only JPEG, 8-bit greyscale, colour or already JBIG2 images will usually yield no output.

The output directory must support hard links, e.g. Btrfs or ext4. This lets the program publish a complete file without overwriting another. For exFAT, write locally first and then copy the PDF. Encrypted files are unsupported. Rewriting a signed PDF invalidates its signature.

## Check a lossless run

Install Poppler with `sudo dnf install poppler-utils`. This compares the decoded images in a monochrome scan. It checks image pixels, not other PDF objects.

```sh
(
    set -eu
    tmp=$(mktemp -d)
    trap 'rm -rf -- "$tmp"' EXIT
    mkdir "$tmp/src" "$tmp/dst"
    pdfimages input.pdf "$tmp/src/page"
    pdfimages lossless.pdf "$tmp/dst/page"
    test -s "$tmp/src/page-000.pbm"
    diff -qr "$tmp/src" "$tmp/dst"
    echo Match
)
```

## Development

```sh
uv run --locked pytest -q
uv run --locked ruff check
uv run --locked ruff format --check
uv build
```

Tests use synthetic images. Round-trip tests require `jbig2` and `pdfimages` and skip if either is absent. The CLI lives in `src/shrink_scan/cli.py`, the PDF processing in `core.py`, and the native build in `encoder.py`.
