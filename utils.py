"""Small reusable controls and resolution-independent artwork."""

from __future__ import annotations

from functools import lru_cache
import math
import tkinter as tk

import customtkinter as ctk
from PIL import Image, ImageDraw, ImageFont

from config import ASSETS


def font(size=13, bold=False):
    return ("Segoe UI", size, "bold" if bold else "normal")


def picture(im, w, h):
    return ctk.CTkImage(light_image=im, dark_image=im, size=(w, h))


@lru_cache(maxsize=32)
def _asset_pixels(name):
    # CTkImage retains widget callbacks. Cache only pixels so closing a card
    # releases its UI, message content and associated Tk images.
    with Image.open(ASSETS / f"{name}.png") as image:
        return image.convert("RGBA")


def asset(name, size):
    return picture(_asset_pixels(name), size, size)


@lru_cache(maxsize=4)
def _logo_pixels(ink, accent):
    im = Image.new("RGBA", (740, 180))
    d = ImageDraw.Draw(im)
    face = ImageFont.truetype(str(ASSETS / "fonts" / "Nunito.ttf"), 152)
    face.set_variation_by_axes([960])
    d.text((-4, -29), "ghostie", fill=ink, font=face)
    x = int(d.textlength("ghostie", face)) + 8
    heart = symbol("heart", accent)
    im.alpha_composite(heart.resize((104, 104), Image.Resampling.LANCZOS), (x, 32))
    box = im.getbbox()
    return im.crop(box)


def wordmark(ink, accent):
    cut = _logo_pixels(ink, accent)
    return picture(cut, round(cut.width / 4), round(cut.height / 4))


@lru_cache(maxsize=96)
def symbol(name, color):
    """24-unit rounded stroke icons, painted at 6x."""
    k = 6
    im = Image.new("RGBA", (24 * k, 24 * k))
    d = ImageDraw.Draw(im)

    def rect(bounds, radius=2, fill=False):
        d.rounded_rectangle(
            tuple(round(v * k) for v in bounds),
            radius * k,
            fill=color if fill else None,
            outline=color,
            width=11,
        )

    def dot(x, y, r):
        d.ellipse(((x - r) * k, (y - r) * k, (x + r) * k, (y + r) * k), fill=color)

    def line(*points, width=11):
        d.line([(x * k, y * k) for x, y in points], color, width, joint="curve")
        for x, y in [points[0], points[-1]]:
            dot(x, y, width / (2 * k))

    if name in ("heart", "loved"):
        path = []
        for i in range(121):
            t = i * math.pi / 60
            x = 12 + 0.61 * 16 * math.sin(t) ** 3
            y = 11 - 0.59 * (
                13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
            )
            path.append((x, y))
        if name == "loved":
            d.polygon([(x * k, y * k) for x, y in path], fill=color)
        line(*path, width=12)
    elif name == "copy":
        rect((8, 8, 21, 21), 3)
        line((4, 15), (3, 14), (3, 5), (5, 3), (14, 3), (15, 4))
    elif name == "trash":
        line((3, 6), (21, 6))
        line((9, 6), (9, 3), (15, 3), (15, 6))
        line((5, 7), (6, 20), (8, 21), (16, 21), (18, 20), (19, 7))
        for x in [10, 14]:
            line((x, 10), (x, 17), width=9)
    elif name == "search":
        d.ellipse((18, 18, 105, 105), outline=color, width=13)
        line((15.6, 15.6), (21, 21), width=13)
    elif name == "gear":
        path = []
        for i in range(8):
            for a, r in [(-22.5, 8.4), (-14, 8.4), (-9, 10.7), (9, 10.7), (14, 8.4)]:
                angle = math.radians(45 * i + a)
                path.append((12 + r * math.cos(angle), 12 + r * math.sin(angle)))
        line(*path, path[0], width=10)
        d.ellipse((50, 50, 94, 94), outline=color, width=11)
    elif name == "pause":
        rect((5, 4, 10, 20), 2, True)
        rect((14, 4, 19, 20), 2, True)
    elif name == "play":
        points = ((7, 4), (20, 12), (7, 20))
        d.polygon([(x * k, y * k) for x, y in points], fill=color)
        line(*points, points[0])
    elif name == "mail":
        rect((2, 5, 22, 19), 3)
        line((3.5, 7), (12, 13), (20.5, 7))
    elif name == "unread":
        rect((2, 6, 21, 20), 3)
        line((3, 8), (11.5, 14), (17, 10))
        d.ellipse((84, 0, 144, 60), fill=(0, 0, 0, 0))
        dot(19, 5, 3.5)
    elif name == "pin":
        line((10, 3), (21, 14), (16, 14), (11, 18), (6, 13), (10, 8), (10, 3))
        line((8, 16), (3, 21))
    elif name in ("fold", "expand"):
        y = 15 if name == "fold" else 9
        line((5, y), (12, 24 - y), (19, y))
    elif name == "back":
        line((14, 5), (7, 12), (14, 19), width=14)
    elif name == "x":
        line((6, 6), (18, 18))
        line((18, 6), (6, 18))
    elif name == "check":
        line((4, 12), (10, 18), (20, 6), width=14)
    else:
        raise ValueError(name)
    return im


def icon(name, color, size=17):
    return picture(symbol(name, color), size, size)


def label(parent, text, color, size=13, bold=False, **kw):
    kw.setdefault("height", size + 5)
    return ctk.CTkLabel(parent, text=text, text_color=color, font=font(size, bold), **kw)


def button(
    parent,
    p,
    text,
    command,
    *,
    image=None,
    bg="transparent",
    color=None,
    width=28,
    height=30,
    size=13,
    tip=None,
    **kwargs,
):
    radius = min(16, height // 2) if text else max(5, (width - 19) // 2)
    opts = dict(hover_color=p.hover, corner_radius=radius, border_spacing=3)
    opts.update(kwargs)
    b = ctk.CTkButton(
        parent,
        text=text,
        command=command,
        width=width,
        height=height,
        font=font(size, True),
        text_color=color or p.ink,
        fg_color=bg,
        image=image,
        **opts,
    )
    if tip:
        tooltip(b, tip, p)
    return b


def tooltip(widget, text, p):
    popup = job = None

    def show():
        nonlocal popup
        if not widget.winfo_exists() or not widget.winfo_viewable():
            return
        popup = tk.Toplevel(widget)
        popup.withdraw()
        popup.overrideredirect(True)
        popup.attributes("-topmost", True)
        tk.Label(popup, bg=p.ink, fg=p.card, text=text, padx=9, pady=4, font=("Segoe UI", 9)).pack()
        popup.update_idletasks()
        x = min(widget.winfo_rootx(), popup.winfo_screenwidth() - popup.winfo_reqwidth() - 5)
        y = widget.winfo_rooty() - popup.winfo_reqheight() - 2
        popup.geometry(f"+{max(0, x)}+{max(0, y)}")
        popup.deiconify()

    def hide(_=None):
        nonlocal popup, job
        if job:
            widget.after_cancel(job)
            job = None
        if popup:
            popup.destroy()
            popup = None

    def schedule(_):
        nonlocal job
        hide()
        job = widget.after(550, show)

    widget.bind("<Enter>", schedule, add="+")
    for event in ("<Leave>", "<Button-1>", "<Unmap>"):
        widget.bind(event, hide, add="+")


class Scroll(ctk.CTkFrame):
    """A single scroll surface per page, without process-wide mouse bindings."""

    def __init__(self, parent, p, animate):
        super().__init__(parent, fg_color=p.bg, corner_radius=0, width=1, height=1)
        self.animate = animate
        self.canvas = tk.Canvas(
            self,
            bg=p.bg,
            borderwidth=0,
            highlightthickness=0,
            width=1,
            height=1,
            yscrollincrement=1,
        )
        self.bar = ctk.CTkScrollbar(
            self,
            command=self.canvas.yview,
            width=8,
            button_color=p.line,
            button_hover_color=p.accent,
            fg_color=p.bg,
            border_spacing=1,
        )
        self.bar.pack(side="right", fill="y")
        self._overflow = True
        self.p = p
        self.canvas.configure(yscrollcommand=self._position)
        self.canvas.pack(fill="both", expand=True)
        self.body = ctk.CTkFrame(self.canvas, fg_color=p.bg, corner_radius=0, height=1)
        self.item = self.canvas.create_window(0, 0, anchor="nw", window=self.body)
        self.body.bind("<Configure>", self._height)
        self.canvas.bind("<Configure>", self._resize)
        self.pending = 0
        self.job = None

    def _position(self, low, high):
        self.bar.set(low, high)
        overflow = float(high) - float(low) < 0.99999
        if overflow != self._overflow:
            self._overflow = overflow
            self.bar.configure(
                button_color=self.p.line if overflow else self.p.bg,
                button_hover_color=self.p.accent if overflow else self.p.bg,
            )

    def _height(self, event):
        self.canvas.configure(scrollregion=(0, 0, event.width, event.height))

    def _resize(self, event):
        self.canvas.itemconfigure(self.item, width=event.width)

    def wheel(self, event):
        if self.body.winfo_height() <= self.canvas.winfo_height():
            return
        self.pending -= int(event.delta * 0.65)
        if self.job is None:
            self._tick()

    def _tick(self):
        amount = self.pending
        if self.animate and abs(amount) > 3:
            amount = round(amount * 0.36)
        self.canvas.yview_scroll(amount, "units")
        self.pending -= amount
        self.job = self.after(16, self._tick) if self.pending else None

    def top(self):
        self.pending = 0
        self.canvas.yview_moveto(0)
