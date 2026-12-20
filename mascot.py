"""Ghostie's expressions and the hand-drawn decorations around the mascot."""

import math
import time
from functools import lru_cache

import customtkinter as ctk
from PIL import Image, ImageDraw

from utils import _asset_pixels, asset, picture, symbol

OUTFITS = ("Classic", "Tiny Headset", "Rainy-Day Bow", "Sleepy Cap")


@lru_cache(maxsize=18)
def outfit_pixels(face, outfit):
    image = _asset_pixels("mascot/" + face).copy()
    draw = ImageDraw.Draw(image)
    ink = "#654653"
    if outfit == "Tiny Headset":
        draw.arc((25, 28, 232, 220), 179, 273, fill=ink, width=13)
        draw.arc((25, 28, 232, 220), 179, 273, fill="#CFBAF5", width=6)
        for x in (21, 201):
            draw.rounded_rectangle((x, 110, x + 32, 164), 12, "#CFBAF5", ink, 6)
        draw.line([(36, 157), (43, 174), (67, 177)], fill=ink, width=5)
        draw.ellipse((62, 171, 77, 182), fill=ink)
    elif outfit == "Rainy-Day Bow":
        draw.polygon([(179, 42), (151, 17), (136, 24), (139, 57), (151, 63),
                      (179, 52), (211, 75), (225, 68), (224, 38), (212, 29)],
                     fill="#9FDCE6", outline=ink, width=5)
        draw.ellipse((167, 35, 191, 58), fill="#DBF9FC", outline=ink, width=5)
        for x, y in ((150, 35), (210, 48), (212, 59)):
            draw.ellipse((x - 3, y - 3, x + 3, y + 3), fill="#FFFFFF")
    elif outfit == "Sleepy Cap":
        draw.polygon([(46, 69), (60, 40), (91, 17), (144, 8), (195, 17), (224, 43),
                      (225, 64), (199, 45), (181, 49), (163, 70)],
                     fill="#BCA6E8", outline=ink, width=6)
        draw.rounded_rectangle((44, 61, 174, 86), 10, "#E7DBFC", ink, 5)
        draw.ellipse((213, 52, 238, 77), fill="#F6DAA6", outline=ink, width=5)
    return image

MESSAGES = {
    "awake": "Ghostie is awakey! ♡",
    "sleep": "Ghostie is sleepy...",
    "ping": "Caught a little ping!",
    "empty": "No pings yet. It's peaceful here.",
    "error": "Oh no! Ghostie needs a little help.",
    "tray": "I'll keep watching your pings!",
}


def confetti(p):
    im = Image.new("RGBA", (480, 460))
    draw = ImageDraw.Draw(im)
    draw.ellipse((106, 398, 373, 427), fill=p.line)

    def star(x, y, size):
        pts = []
        for i in range(8):
            a = math.pi * i / 4
            r = size if i % 2 == 0 else size * 0.37
            pts.append((x + r * math.cos(a), y + 1.14 * r * math.sin(a)))
        draw.polygon(pts, "#FFE28D", outline="#DD9952", width=4)

    star(68, 108, 28)
    star(398, 300, 19)
    star(108, 37, 11)
    for x, y in [(428, 168), (98, 359), (64, 208)]:
        draw.ellipse((x - 6, y - 6, x + 6, y + 6), fill="#E995B4")
    for i in range(5):
        a = i * math.tau / 5
        x, y = 53 + 17 * math.cos(a), 299 + 17 * math.sin(a)
        draw.ellipse((x - 12, y - 12, x + 12, y + 12), "#ED9AB5")
    draw.ellipse((45, 291, 61, 307), "#FFF3A9")
    im.alpha_composite(symbol("loved", "#F08DAE").resize((56, 56)).rotate(-18, expand=1), (386, 51))
    return picture(im, 120, 115)


class Mascot(ctk.CTkFrame):
    def __init__(self, parent, palette, animated, *, plain=False, outfit="Classic"):
        super().__init__(
            parent,
            width=78 if plain else 120,
            height=78 if plain else 115,
            fg_color=palette.bg,
            corner_radius=0,
        )
        self.animated, self.expression = animated, "awake"
        self.outfit = outfit
        self.start = time.monotonic()
        self.size = 66 if plain else 80
        if not plain:
            self.back = ctk.CTkLabel(self, text="", image=confetti(palette), width=120, height=115)
            self.back.place(x=0, y=0)
        self.face = ctk.CTkLabel(self, text="", width=self.size, height=self.size)
        self.showing = None
        self._render()
        if animated:
            self.after(90, self._tick)

    def set(self, state):
        if self.expression != state:
            self.expression = state
            self.start = time.monotonic()
            self._render()

    def set_outfit(self, outfit):
        self.outfit = outfit
        self.showing = None
        self._render()

    def _render(self):
        t = time.monotonic() - self.start if self.animated else 0
        amplitude = 5 if self.expression == "ping" else 3
        y = 15 + round(amplitude * math.sin(t * (8 if self.expression == "ping" else 2.3)))
        face = self.expression
        if face == "awake" and t % 4.8 > 4.58:
            face = "blink"
        if self.showing != (face, y):
            if not self.showing or self.showing[0] != face:
                image = (
                    asset("mascot/" + face, self.size)
                    if self.outfit == "Classic"
                    else picture(outfit_pixels(face, self.outfit), self.size, self.size)
                )
                self.face.configure(image=image)
            self.face.place(
                x=(78 - self.size) // 2 if self.size == 66 else 20,
                y=y - 9 if self.size == 66 else y,
            )
            self.showing = (face, y)

    def _tick(self):
        visible = self.winfo_viewable()
        if visible:
            self._render()
        self.after(90 if visible else 600, self._tick)
