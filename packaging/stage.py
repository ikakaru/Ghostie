"""Stage the one-file build for Windows package registration or MakeAppx."""

import argparse
import re
import shutil
from pathlib import Path
from xml.dom import minidom

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
LOGO_SIZES = (44, 50, 150)


def architecture(exe: Path) -> str:
    """Use the built executable's architecture even on a different build host."""
    with exe.open("rb") as binary:
        binary.seek(0x3C)
        binary.seek(int.from_bytes(binary.read(4), "little"))
        if binary.read(4) != b"PE\0\0":
            raise ValueError("Ghostie.exe does not have a valid PE header.")
        machine = int.from_bytes(binary.read(2), "little")
    names = {0x014C: "x86", 0x8664: "x64", 0xAA64: "arm64"}
    if machine not in names:
        raise ValueError(f"Unsupported PE machine code 0x{machine:04x}.")
    return names[machine]


def stage(root: Path, version: str | None) -> Path:
    exe = root / "dist" / "Ghostie.exe"
    target = root / "dist" / "GhostieApp"
    if not exe.is_file():
        raise ValueError("Run build.bat first to create dist\\Ghostie.exe.")
    # MakeAppx packs the entire tree, so reject accidental extras such as logs.
    # Windows creates an empty, hidden metadata directory on local registration.
    allowed = {"AppxManifest.xml", "Ghostie.exe", "Assets", "microsoft.system.package.metadata"}
    allowed.update(f"Assets/Logo{size}.png" for size in LOGO_SIZES)
    for path in target.rglob("*"):
        if path.is_symlink() or path.relative_to(target).as_posix() not in allowed:
            raise ValueError(f"Unexpected file in the package layout: {path}")

    document = minidom.parse(str(root / "packaging" / "AppxManifest.xml"))
    identity = document.getElementsByTagName("Identity")[0]
    identity.setAttribute("ProcessorArchitecture", architecture(exe))
    if version is not None:
        if not re.fullmatch(r"[1-9][0-9]{0,4}(?:\.[0-9]{1,5}){3}", version) or any(
            int(value) > 65535 for value in version.split(".")
        ):
            raise ValueError("Use four version numbers up to 65535, e.g. 1.0.1.0.")
        identity.setAttribute("Version", version)

    with Image.open(root / "assets" / "icons" / "ghostie.ico") as icon:
        logos = target / "Assets"
        logos.mkdir(parents=True, exist_ok=True)
        for size in LOGO_SIZES:
            logo = icon.resize((size, size), Image.Resampling.LANCZOS)
            logo.save(logos / f"Logo{size}.png")
    try:
        shutil.copyfile(exe, target / "Ghostie.exe")
    except PermissionError as exc:
        raise ValueError("Quit Ghostie from the tray before replacing its executable.") from exc
    manifest = target / "AppxManifest.xml"
    manifest.write_bytes(document.toxml(encoding="utf-8"))
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", help="Override the Windows package version.")
    args = parser.parse_args()
    try:
        output = stage(ROOT, args.version)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(f"Windows package layout ready at {output}")
