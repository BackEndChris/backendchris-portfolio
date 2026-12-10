"""Build the stylesheet with the pinned Tailwind standalone CLI (no Node/npm).

    python scripts/tailwind.py            # writes assets/site.css

The binary is downloaded once into bin/ and its SHA-256 is checked against the pin below before every
run, so a tampered or truncated download is never executed. To upgrade, change VERSION and take the new
digests from the release's sha256sums.txt.
"""

import hashlib
import os
import platform
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

VERSION = "v4.3.5"
SHA256 = {
    "tailwindcss-linux-arm64": "ffcd0d21dbd7c605dc12743ff0c0b47debc963c86b399674084c1c8f2c96ecad",
    "tailwindcss-linux-x64": "e47695cee3f0d90623a91f3939b08bdee610eb5ad99340adff9d4145b284d6cc",
    "tailwindcss-macos-arm64": "f3f4f5d1727e2b693b8f1c9a1492b5dd87008c86ea286bee1589cb458e6235fc",
    "tailwindcss-macos-x64": "a63702686a3ed048b3135d84a73be49ea9d47f880c9b20e54b3ef60934ad8cdf",
    "tailwindcss-windows-x64.exe": "2803583268c53f4713e89943e211081fddb186c0a4a7d07b5c342c6ae853ec95",
}
ROOT = Path(__file__).resolve().parent.parent


class ChecksumError(RuntimeError):
    pass


def asset_name() -> str:
    system = {"Linux": "linux", "Darwin": "macos", "Windows": "windows"}[platform.system()]
    machine = platform.machine().lower()
    arch = {"x86_64": "x64", "amd64": "x64", "aarch64": "arm64", "arm64": "arm64"}[machine]
    name = f"tailwindcss-{system}-{arch}" + (".exe" if system == "windows" else "")
    if name not in SHA256:
        raise ChecksumError(f"No pinned Tailwind binary for {name}")
    return name


def verify(path: Path, expected: str) -> None:
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual != expected:
        raise ChecksumError(f"Checksum mismatch for {path.name}: expected {expected}, got {actual}")


def ensure_binary() -> Path:
    name = asset_name()
    target = ROOT / "bin" / f"{VERSION}-{name}"
    if not target.exists():
        target.parent.mkdir(exist_ok=True)
        url = f"https://github.com/tailwindlabs/tailwindcss/releases/download/{VERSION}/{name}"
        print(f"Downloading {url}")
        partial = target.with_suffix(target.suffix + ".part")
        with urllib.request.urlopen(url, timeout=60) as response, partial.open("wb") as out:
            shutil.copyfileobj(response, out)
        verify(partial, SHA256[name])
        os.replace(partial, target)
    verify(target, SHA256[name])
    target.chmod(0o755)
    return target


def main() -> int:
    binary = ensure_binary()
    command = [str(binary), "-i", "styles/input.css", "-o", "assets/site.css", "--minify"]
    return subprocess.run(command, cwd=ROOT).returncode


if __name__ == "__main__":
    sys.exit(main())
