"""Anti-aliased corners for the native Tk tool window on Windows."""

import ctypes as c
from ctypes import wintypes as w
import struct

from PIL import Image, ImageColor, ImageDraw

user = c.windll.user32
gdi = c.windll.gdi32
for function in (
    user.CreateWindowExW,
    gdi.CreateRoundRectRgn,
    gdi.CreateCompatibleDC,
    gdi.CreateDIBSection,
    gdi.SelectObject,
):
    function.restype = w.HANDLE


def corners(width, height, radius, color):
    # Only cover the gap between the circular clipping region and the
    # continuous outer curve. Leave the interactive interior transparent.
    scale = 8
    r = radius * scale
    mask = Image.new("L", (r, r))
    draw = ImageDraw.Draw(mask)
    for y in range(r):
        x = r * (1 - (1 - (1 - (y + 0.5) / r) ** 2.6) ** (1 / 2.6))
        draw.line((round(x), y, r, y), fill=255)
    draw.ellipse((4 * scale, 4 * scale, 2 * r - 4 * scale, 2 * r - 4 * scale), fill=0)
    tile = Image.new("RGBA", (radius, radius), ImageColor.getrgb(color))
    tile.putalpha(mask.resize(tile.size, Image.Resampling.BOX))
    frame = Image.new("RGBA", (width, height))
    for x, y in (
        (0, 0),
        (0, height - radius),
        (width - radius, height - radius),
        (width - radius, 0),
    ):
        frame.paste(tile, (x, y))
        tile = tile.transpose(Image.Transpose.ROTATE_90)
    return frame.convert("RGBa").tobytes("raw", "BGRa")


def paint(edge, width, height, pixels):
    dc = w.HDC(gdi.CreateCompatibleDC(None))
    info = struct.pack("<IiiHH24x", 40, width, -height, 1, 32)
    bits = c.c_void_p()
    bitmap = w.HANDLE(gdi.CreateDIBSection(dc, info, 0, c.byref(bits), None, 0))
    try:
        if not bitmap:
            return False
        c.memmove(bits, pixels, len(pixels))
        old = w.HANDLE(gdi.SelectObject(dc, bitmap))
        size, origin = w.SIZE(width, height), w.POINT()
        blend = (c.c_ubyte * 4)(0, 0, 255, 1)
        try:
            return user.UpdateLayeredWindow(
                edge, None, None, c.byref(size), dc, c.byref(origin), 0, blend, 2
            )
        finally:
            gdi.SelectObject(dc, old)
    finally:
        if bitmap:
            gdi.DeleteObject(bitmap)
        gdi.DeleteDC(dc)


class WindowEdge:
    def __init__(self, owner):
        self.owner = owner
        self.key = None
        # An owned, click-through tool window follows the lifetime and stacking
        # of its owner. It never activates or receives keyboard input.
        styles = 0x80000 | 0x20 | 0x80 | 0x08000000
        self.edge = w.HWND(
            user.CreateWindowExW(
                styles, "STATIC", "", 0x80000000, 0, 0, 0, 0, owner, None, None, None
            )
        )

    def hide(self):
        if self.edge:
            user.ShowWindow(self.edge, 0)

    def sync(self, color):
        rect = w.RECT()
        user.GetWindowRect(self.owner, c.byref(rect))
        width, height = rect.right - rect.left, rect.bottom - rect.top
        if min(width, height) < 100:
            return
        key = width, height, color
        if key != self.key:
            radius = round(min(width, height) * 0.14)
            self.ready = self.edge and paint(
                self.edge, width, height, corners(width, height, radius, color)
            )
            diameter = radius * 2
            region = w.HANDLE(
                gdi.CreateRoundRectRgn(0, 0, width + 1, height + 1, diameter, diameter)
            )
            self.key = key
            if region and not user.SetWindowRgn(self.owner, region, True):
                gdi.DeleteObject(region)
        if self.ready and user.IsWindowVisible(self.owner):
            user.SetWindowPos(self.edge, None, rect.left, rect.top, 0, 0, 0x255)
