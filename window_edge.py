"""Anti-aliased corners for the native Tk tool window on Windows."""

import ctypes as c
from ctypes import wintypes as w
import struct

from PIL import Image, ImageColor, ImageDraw

user = c.windll.user32
gdi = c.windll.gdi32
for function in (
    user.CreateWindowExW,
    gdi.ExtCreateRegion,
    gdi.CreateCompatibleDC,
    gdi.CreateDIBSection,
    gdi.SelectObject,
):
    function.restype = w.HANDLE


def corner_mask(radius):
    scale = 8
    r = radius * scale
    mask = Image.new("L", (r, r))
    draw = ImageDraw.Draw(mask)
    for y in range(r):
        x = r * (1 - (1 - (1 - (y + 0.5) / r) ** 2.6) ** (1 / 2.6))
        draw.line((round(x), y, r, y), fill=255)
    return mask.resize((radius, radius), Image.Resampling.BOX)


def outline(width, height, mask):
    # Each row includes all fully opaque pixels of the same curve used by
    # the translucent edge, even when Explorer temporarily covers that edge.
    radius = mask.width
    rows = []
    for y in range(radius):
        inset = next((x for x in range(radius) if mask.getpixel((x, y)) == 255), radius)
        rows.append((inset, y, width - inset, y + 1))
    rows.append((0, radius, width, height - radius))
    rows.extend((l, height - b, r, height - t) for l, t, r, b in reversed(rows[:-1]))
    # RGNDATAHEADER followed by sorted, non-overlapping RECTs.
    header = struct.pack("<8I", 32, 1, len(rows), 16 * len(rows), 0, 0, width, height)
    data = header + b"".join(struct.pack("<4i", *row) for row in rows)
    return w.HANDLE(gdi.ExtCreateRegion(None, len(data), data))


def corners(width, height, radius, color):
    mask = corner_mask(radius)
    # Leave only partially covered pixels in the click-through layer.
    mask = mask.point(lambda a: a if a < 255 else 0)
    tile = Image.new("RGBA", (radius, radius), ImageColor.getrgb(color))
    tile.putalpha(mask)
    frame = Image.new("RGBA", (width, height))
    for x in (0, width - radius):
        frame.paste(tile, (x, 0))
        frame.paste(tile.transpose(Image.Transpose.FLIP_TOP_BOTTOM), (x, height - radius))
        tile = tile.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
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

    def follow_desktop(self, desktop):
        if self.edge and user.GetWindow(self.owner, 2) == desktop:
            # Explorer can split the two windows during Win+D. Insert the
            # edge immediately behind the widget without activating either.
            user.SetWindowPos(self.edge, self.owner, 0, 0, 0, 0, 0x213)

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
            region = outline(width, height, corner_mask(radius))
            self.key = key
            if region and not user.SetWindowRgn(self.owner, region, True):
                gdi.DeleteObject(region)
        if self.ready and user.IsWindowVisible(self.owner):
            user.SetWindowPos(self.edge, None, rect.left, rect.top, 0, 0, 0x255)
