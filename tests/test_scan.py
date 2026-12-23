"""Small synthetic fixtures only. No user documents are needed."""

import shutil
import subprocess
from pathlib import Path

import pikepdf as pdf
import pytest
from PIL import Image, ImageDraw

from shrink_scan.core import Cleaning, remove_dots, shrink
from shrink_scan.encoder import find_encoder


def test_single_dots_and_diagonal_strokes():
    image = Image.new("1", (9, 9), 255)
    for xy in [(2, 2), (5, 5), (6, 6)]:
        image.putpixel(xy, 0)
    expected = image.copy()
    expected.putpixel((2, 2), 255)
    assert remove_dots(image) == expected


def test_no_overwrite(tmp_path: Path):
    src = tmp_path / "original.pdf"
    src.write_bytes(b"keep")
    with pytest.raises(FileExistsError):
        shrink(src, src)
    assert src.read_bytes() == b"keep"


def test_no_eligible_images(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    src, dst = tmp_path / "blank.pdf", tmp_path / "out.pdf"
    with pdf.new() as doc:
        doc.add_blank_page()
        doc.save(src)
    monkeypatch.setattr("shrink_scan.core.find_encoder", lambda: Path("unused"))
    with pytest.raises(ValueError, match="No eligible"):
        shrink(src, dst)
    assert not dst.exists()


def scan(offset: int) -> Image.Image:
    image = Image.new("1", (512, 512), 255)
    draw = ImageDraw.Draw(image)
    for y in range(12, 490, 12):
        draw.line((16, y, 475, y), fill=0, width=2)
        for x in range(30, 470, 12):
            draw.point((x + offset, y + 6), fill=0)
    return image


@pytest.mark.parametrize(
    "mode,shared", [(mode, False) for mode in Cleaning] + [(Cleaning.COVER, True)]
)
def test_round_trip(tmp_path: Path, mode: Cleaning, shared: bool):
    try:
        find_encoder()
    except FileNotFoundError as exc:
        pytest.skip(str(exc))
    if not shutil.which("pdfimages"):
        pytest.skip("Install poppler-utils for independent decoding.")
    src, dst = tmp_path / "two pages.pdf", tmp_path / "out.pdf"
    images = [scan(0), scan(2)]
    images[0].save(src, save_all=True, append_images=images[1:])
    # Exercise both the single-name and the one-element array forms of /Filter.
    with pdf.open(src, allow_overwriting_input=True) as doc:
        obj = next(iter(doc.pages[0].get_images().values()))
        if isinstance(obj.Filter, pdf.Array):
            obj.Filter = obj.Filter[0]
            obj.DecodeParms = obj.DecodeParms[0]
        if shared:
            doc.pages[1].Resources = doc.pages[0].Resources
            images[1] = images[0]
        doc.pages[1].Rotate = 90
        doc.save(src)
    result = shrink(src, dst, mode)
    assert result.images == (1 if shared else 2)
    assert result.after < result.before
    with pdf.open(dst) as doc:
        assert len(doc.pages) == 2
        assert doc.pages[1].Rotate == 90
        assert list(doc.pages[0].MediaBox) == [0, 0, 512, 512]
    subprocess.run(["pdfimages", dst, tmp_path / "image"], check=True)
    for index, expected in enumerate(images):
        if mode is Cleaning.ALL or (
            mode is Cleaning.COVER and index == 0 and not shared
        ):
            expected = remove_dots(expected)
        with Image.open(tmp_path / f"image-{index:03}.pbm") as actual:
            assert actual.size == expected.size
            assert actual.tobytes() == expected.tobytes()
