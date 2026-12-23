"""Locate the native encoder, or build it on explicit request."""

import hashlib
import os
import shutil
import subprocess
import tarfile
from pathlib import Path
from tempfile import TemporaryDirectory

VERSION = "0.32"
URL = f"https://github.com/agl/jbig2enc/archive/refs/tags/{VERSION}.tar.gz"
SHA256 = "5b3b1c48617e5b1608f916a78038ea867a2c9eb20c2ff34a78a48a243f655c2a"


def local_encoder() -> Path:
    base = Path(os.getenv("XDG_DATA_HOME") or Path.home() / ".local/share")
    return base / "shrink-scan" / f"jbig2-{VERSION}"


def find_encoder() -> Path:
    local = local_encoder()
    if local.is_file() and os.access(local, os.X_OK):
        return local
    if binary := shutil.which("jbig2"):
        return Path(binary).resolve()
    raise FileNotFoundError("Missing jbig2. Run 'uv run shrink-scan --setup' first.")


def build_encoder() -> Path:
    target = local_encoder()
    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=target.parent) as directory:
        root = Path(directory)
        archive = root / "src.tar.gz"
        subprocess.run(
            ["curl", "-fsSL", "--retry", "2", "--max-time", "120", URL, "-o", archive],
            check=True,
        )
        if hashlib.sha256(archive.read_bytes()).hexdigest() != SHA256:
            raise ValueError("Unexpected jbig2enc archive checksum. Build cancelled.")
        with tarfile.open(archive) as tar:
            tar.extractall(root, filter="data")
        sources = sorted((root / f"jbig2enc-{VERSION}" / "src").glob("*.cc"))
        binary = root / "jbig2"
        subprocess.run(
            [
                "g++",
                "-std=c++17",
                "-O2",
                f'-DVERSION="{VERSION}"',
                *sources,
                "-lleptonica",
                "-o",
                binary,
            ],
            check=True,
        )
        binary.replace(target)
    return target
