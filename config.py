"""Paths for source, portable builds and registered Windows app packages."""

import ctypes
import os
import sys
from pathlib import Path

TITLE = "muu"
ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets"


def _family() -> str | None:
    if sys.platform == "win32":
        size = ctypes.c_uint32(128)
        buffer = ctypes.create_unicode_buffer(size.value)
        result = ctypes.windll.kernel32.GetCurrentPackageFamilyName(ctypes.byref(size), buffer)
        if result == 0 and buffer.value.startswith("Ghostie.LittleGhost_"):
            return buffer.value
    return None


PACKAGE_FAMILY = _family()
LOCAL = Path(os.getenv("LOCALAPPDATA", Path.home()))
if PACKAGE_FAMILY:
    HOME = LOCAL / "Packages" / PACKAGE_FAMILY / "LocalState"
elif getattr(sys, "frozen", False):
    HOME = LOCAL / "Ghostie"
else:
    HOME = ROOT
DATA = HOME / "data"
# A local source checkout can share the registered app's per-user history.
family_file = ROOT / "data" / "package-family.txt"
if not PACKAGE_FAMILY and not getattr(sys, "frozen", False) and family_file.exists():
    family = family_file.read_text(encoding="utf-8").strip()
    if family.startswith("Ghostie.LittleGhost_") and Path(family).name == family:
        shared = LOCAL / "Packages" / family / "LocalState" / "data"
        if (shared / "mentions.db").is_file():
            DATA = shared
EXPORTS = Path.home() / "Documents" if PACKAGE_FAMILY else HOME / "exports"
