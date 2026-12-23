"""Replace eligible PDF image streams without rendering the pages."""

import os
import subprocess
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from tempfile import TemporaryDirectory

import pikepdf as pdf
from PIL import Image, ImageChops, ImageFilter

from .encoder import find_encoder


class Cleaning(Enum):
    NONE = "none"
    COVER = "cover"
    ALL = "all"


@dataclass(frozen=True)
class Result:
    images: int
    before: int
    after: int


def remove_dots(image: Image.Image) -> Image.Image:
    """Erase a black pixel only when all eight neighbours are white."""
    grey = image.convert("L")
    # For a binary image the clipped sum is white iff >= 8 pixels are white.
    mask = grey.filter(ImageFilter.Kernel((3, 3), [1] * 9, scale=1, offset=-7 * 255))
    return ImageChops.lighter(grey, mask).convert("1")


def eligible(obj: pdf.Object) -> bool:
    return (
        obj.get("/Filter")
        in (pdf.Name.CCITTFaxDecode, pdf.Array([pdf.Name.CCITTFaxDecode]))
        and obj.get("/ColorSpace") == pdf.Name.DeviceGray
        and obj.get("/BitsPerComponent") == 1
        and "/Decode" not in obj
        and not obj.get("/ImageMask", False)
    )


def recompress(doc: pdf.Pdf, cleaning: Cleaning, png: Path) -> int:
    encoder = find_encoder()
    # A shared image stream changes on every page referencing it.
    shared = set()
    if cleaning is Cleaning.COVER:
        shared = {
            obj.objgen
            for page in list(doc.pages)[1:]
            for obj in page.get_images().values()
        }

    count = 0
    for number, page in enumerate(doc.pages, 1):
        for obj in page.get_images().values():
            if not eligible(obj):
                continue
            image = pdf.PdfImage(obj).as_pil_image()
            if image.mode != "1":
                continue
            if cleaning is Cleaning.ALL or (
                cleaning is Cleaning.COVER and number == 1 and obj.objgen not in shared
            ):
                image = remove_dots(image)
            image.save(png)
            # -p emits a PDF-ready generic region. Never enable symbol matching.
            data = subprocess.check_output([encoder, "-p", png])
            if not data:
                raise ValueError(f"Empty encoder output on page {number}")
            if len(data) < obj.Length:
                obj.write(data, filter=pdf.Name.JBIG2Decode)
                count += 1
    return count


def shrink(src: Path, dst: Path, cleaning: Cleaning = Cleaning.NONE) -> Result:
    """Write a new PDF only if smaller. Leave the input and existing files alone."""
    if os.path.lexists(dst):
        raise FileExistsError(f"Refusing to overwrite {dst}")
    before = src.stat().st_size
    with pdf.open(src) as doc, TemporaryDirectory(dir=dst.parent) as tmp:
        if doc.is_encrypted:
            raise ValueError("Encrypted PDFs are unsupported.")
        count = recompress(doc, cleaning, Path(tmp) / "image.png")
        if not count:
            raise ValueError(
                "No eligible CCITT images became smaller. No output written."
            )
        result = Path(tmp) / "result.pdf"
        doc.save(
            result, min_version="1.4", object_stream_mode=pdf.ObjectStreamMode.generate
        )
        after = result.stat().st_size
        if after >= before:
            raise ValueError("No overall saving. No output written.")
        # This fails safely even if someone created dst during compression.
        os.link(result, dst)
        return Result(count, before, after)
