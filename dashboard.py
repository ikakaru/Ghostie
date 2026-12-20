"""Dashboard presentation. The application owns the listener and the database."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from tkinter import font as tkfont, messagebox
import zlib
import tkinter as tk

import customtkinter as ctk
from PIL import Image, ImageTk

from mascot import Mascot, OUTFITS, outfit_pixels
from utils import Scroll, asset, button, font, icon, label, wordmark

PAGE = 15


def identity(record, size):
    who = record.sender or record.title or record.source
    animal = ("bunny", "cat", "bear", "chick", "frog")[zlib.crc32(who.encode()) % 5]
    return who, asset("icons/" + animal, size)


class PingCard(ctk.CTkFrame):
    """Single clickable preview. All actions belong to the detail page."""

    def __init__(self, page, record):
        p = page.p
        super().__init__(page.scroll.body, fg_color=p.bg, height=41, corner_radius=0)
        self.record = record
        who, avatar = identity(record, 28)
        ctk.CTkLabel(self, image=avatar, text="", width=28).place(x=1, y=5)
        name = page.fit(who, page.name_font, 159)
        label(self, name, p.ink, 12, True).place(x=37, y=1)
        body = page.fit(record.content or record.server or record.source, page.preview_font, 218)
        label(self, body, p.muted, 11).place(x=37, y=18)
        when = record.created.astimezone()
        stamp = when.strftime("%H:%M" if when.date() == datetime.now().date() else "%b %d")
        label(self, stamp, p.muted, 10).place(relx=1, x=-4, y=2, anchor="ne")
        if not record.is_read:
            ctk.CTkFrame(self, width=6, height=6, corner_radius=3, fg_color=p.accent).place(
                relx=1, x=-48, y=7
            )
        ctk.CTkFrame(self, height=1, fg_color=p.line, corner_radius=0).place(y=40, relwidth=1)
        for part in [self, *self.winfo_children()]:
            part.configure(cursor="hand2")
            part.bind("<Button-1>", lambda _: page.open_detail(record), add="+")


class Detail(ctk.CTkFrame):
    def __init__(self, page, record):
        p = page.p
        super().__init__(page, fg_color=p.bg, corner_radius=0)
        self.page, self.record = page, record
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", padx=10, pady=(9, 5))
        button(bar, p, "", page.close_detail, image=icon("back", p.ink), tip="back").pack(
            side="left"
        )
        self.feedback = label(bar, "", p.strong, 12, True)
        self.feedback.pack(side="left", padx=5)
        page.app.draggable(bar, self.feedback)
        for glyph, action, tip in [
            ("trash", self.delete, "delete local copy"),
            ("copy", self.copy, "copy message"),
            ("heart", self.favorite, "toggle favorite"),
        ]:
            b = button(bar, p, "", action, image=icon(glyph, p.ink), tip=tip, width=32)
            b.pack(side="right")
            if glyph == "heart":
                self.heart = b

        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.pack(side="bottom", fill="x", padx=15, pady=12)
        label(footer, "Captured \u00b7 " + record.classification, p.muted, 12).pack(side="left")
        self.read_btn = button(footer, p, "read", self.read, bg=p.selected, width=78, height=27)
        self.read_btn.pack(side="right")
        self.scroll = Scroll(self, p, page.app.prefs.animations)
        self.scroll.pack(fill="both", expand=True, padx=(15, 6))
        body = self.scroll.body
        who, avatar = identity(record, 40)
        head = ctk.CTkFrame(body, fg_color="transparent")
        head.pack(fill="x", pady=(4, 6))
        ctk.CTkLabel(head, text="", image=avatar, width=40).pack(side="left", padx=(0, 10))
        label(head, who, p.ink, 16, True, wraplength=204, justify="left").pack(anchor="w")
        meta = "  \u00b7  ".join(
            x for x in (record.server, "#" + record.channel if record.channel else None) if x
        )
        label(head, meta or record.source, p.muted, 12, wraplength=204, justify="left").pack(
            anchor="w"
        )
        label(
            body, record.created.astimezone().strftime("%b %d, %Y  \u00b7  %H:%M:%S"), p.muted, 12
        ).pack(anchor="w", pady=4)
        ctk.CTkFrame(body, height=1, fg_color=p.line).pack(fill="x", pady=8)
        label(
            body,
            record.content or "No message preview available.",
            p.ink,
            14,
            wraplength=253,
            justify="left",
            anchor="w",
        ).pack(fill="x", pady=5)
        self.sync()

    def sync(self):
        p = self.page.p
        self.feedback.configure(
            text="copied!" if self.page.app.flash.startswith("Copied") else "little ping"
        )
        self.read_btn.configure(text="read" if self.record.is_read else "unread")
        self.heart.configure(image=icon("loved" if self.record.favorite else "heart", p.strong, 18))

    def favorite(self):
        self.page.app.db.set_favorite(self.record.id, not self.record.favorite)
        self.record = replace(self.record, favorite=not self.record.favorite)
        self.sync()

    def read(self):
        self.page.app.db.set_read(self.record.id, not self.record.is_read)
        self.record = replace(self.record, is_read=not self.record.is_read)
        self.page.update_counts()
        self.sync()

    def copy(self):
        app = self.page.app
        app.clipboard_clear()
        app.clipboard_append(self.record.content)
        app.notice("Copied to clipboard ♡")

    def delete(self):
        if messagebox.askyesno(
            "Remove this ping?",
            "Delete this local copy? Discord and Windows notifications will stay untouched.",
            parent=self.page.app,
        ):
            self.page.app.db.delete(self.record.id)
            self.page.close_detail()


class Dashboard(ctk.CTkFrame):
    def __init__(self, app):
        self.app, self.p = app, app.p
        p = self.p
        super().__init__(app, fg_color=p.bg, corner_radius=0)
        self.tab = app.tab
        self.search_job = self.detail = self.end = None
        self.cards, self.numbers = {}, []
        self.name_font = tkfont.Font(self, family="Segoe UI", size=-12, weight="bold")
        self.preview_font = tkfont.Font(self, family="Segoe UI", size=-11)
        self.header()
        self.stats_bar()
        self.filters()
        self.scroll = Scroll(self, p, app.prefs.animations)
        self.scroll.pack(fill="both", expand=True, padx=(13, 7), pady=(4, 17))
        self.scroll.body.grid_columnconfigure(0, weight=1)
        self.scroll.canvas.configure(yscrollcommand=self.scrolled)
        self.has_more = self.loading = False
        self.refresh()

    def header(self):
        app, p = self.app, self.p
        bar = ctk.CTkFrame(self, fg_color="transparent", height=39)
        bar.pack(fill="x")
        logo = wordmark(p.ink, p.accent)
        logo.configure(size=(110, round(110 * logo.cget("size")[1] / logo.cget("size")[0])))
        brand = ctk.CTkLabel(bar, text="", image=logo, height=26)
        brand.place(x=21, y=11)

        def control(x, glyph, command, tip):
            b = button(
                bar, p, "", command, image=icon(glyph, p.ink, 16), width=26, height=26, tip=tip
            )
            b.place(x=x - 7, y=10)
            return b

        self.pin = control(208, "pin", self.toggle_pin, "always on top")
        self.pin.configure(fg_color=p.selected if app.prefs.topmost else "transparent")
        self.toggle = control(236, "pause", app.toggle, "pause / resume")
        control(264, "gear", app.settings, "settings")
        if app.demo:
            self.add_btn = button(bar, p, "demo +", app.sample, size=11, height=22, color=p.strong)
            self.add_btn.place(x=137, y=8)
        hero = ctk.CTkFrame(self, fg_color="transparent", height=76)
        hero.pack(fill="x")
        self.ghost = Mascot(hero, p, app.prefs.animations, plain=True, outfit=app.prefs.outfit)
        self.ghost.place(x=14, y=0)
        bubble = ctk.CTkFrame(hero, fg_color=p.card, corner_radius=15, width=183, height=54)
        bubble.place(x=100, y=11)
        tail = tk.Canvas(hero, width=11, height=14, highlightthickness=0, bg=p.bg)
        tail.create_polygon(0, 9, 11, 0, 11, 14, fill=p.card)
        tail.place(x=90, y=34)
        self.hello = label(
            bubble, "hello, " + self.fit(app.prefs.name, self.name_font, 102) + "!", p.ink, 13, True
        )
        self.hello.place(x=13, y=7)
        self.status = label(bubble, "", p.muted, 12)
        self.status.place(x=13, y=27)
        self.status.bind(
            "<Button-1>", lambda _: app.help_access() if app.state_name() == "error" else None
        )
        app.draggable(bar, brand, hero, bubble, self.hello)
        app.draggable(self.ghost, self.ghost.face, on_click=self.show_outfits)

    def show_outfits(self):
        if not hasattr(self, "outfit_menu"):
            p = self.p
            self.outfit_choice = tk.StringVar(self, self.app.prefs.outfit)
            self.outfit_menu = tk.Menu(
                self, tearoff=False, bg=p.card, fg=p.ink, activebackground=p.hover,
                activeforeground=p.ink, font=font(11), borderwidth=1, relief="solid",
            )
            self.outfit_previews = []
            for outfit in OUTFITS:
                pixels = outfit_pixels("awake", outfit).resize((25, 25), Image.Resampling.LANCZOS)
                preview = ImageTk.PhotoImage(pixels, master=self)
                self.outfit_previews.append(preview)
                self.outfit_menu.add_radiobutton(
                    label=outfit, image=preview, compound="left",
                    variable=self.outfit_choice, value=outfit,
                    command=lambda choice=outfit: self.choose_outfit(choice),
                )
        menu = self.outfit_menu
        menu.update_idletasks()
        width = menu.winfo_reqwidth()
        left = self.app.winfo_rootx() - width - 8
        # Let Tk clamp the menu to the current display if there is no room.
        if left < self.app.winfo_vrootx():
            left = self.app.winfo_rootx() + self.app.winfo_width() + 8
        menu.tk_popup(left, self.ghost.winfo_rooty())

    def choose_outfit(self, outfit):
        prefs = replace(self.app.prefs, outfit=outfit)
        prefs.save(self.app.pref_path)
        self.app.prefs = prefs
        self.ghost.set_outfit(outfit)

    def toggle_pin(self):
        prefs = replace(self.app.prefs, topmost=not self.app.prefs.topmost)
        prefs.save(self.app.pref_path)
        self.app.prefs = prefs
        self.app.attributes("-topmost", prefs.topmost)
        self.pin.configure(fg_color=self.p.selected if prefs.topmost else "transparent")

    @staticmethod
    def fit(value, face, width):
        value = " ".join(value.split())
        if face.measure(value) <= width:
            return value
        n = min(len(value), width)
        while n and face.measure(value[:n] + "…") > width:
            n -= 1
        return value[:n].rstrip() + "…"

    def stats_bar(self):
        p = self.p
        bar = ctk.CTkFrame(self, fg_color="transparent", height=54)
        bar.pack(fill="x", padx=12, pady=(2, 6))
        self.tiles = {}
        for i, (key, title, glyph, bg) in enumerate(
            [
                ("All Pings", "total pings", "letter", p.pink),
                ("Today", "today's pings", "tulip", p.mint),
                ("Unread", "unread pings", "bow", p.lilac),
            ]
        ):
            x = i * 94
            tile = ctk.CTkFrame(
                bar,
                width=88,
                height=54,
                fg_color=bg,
                corner_radius=15,
                border_width=1,
                border_color=bg,
            )
            tile.place(x=x, y=0)
            self.tiles[key] = (tile, bg)
            number = label(
                tile,
                "0",
                p.ink,
                16,
                True,
                image=asset("icons/" + glyph, 22),
                compound="left",
                height=24,
            )
            number.place(relx=0.5, y=4, anchor="n")
            self.numbers.append(number)
            label(tile, title, p.ink, 11).place(relx=0.5, y=30, anchor="n")
            for part in [tile, *tile.winfo_children()]:
                part.configure(cursor="hand2")
                part.bind("<Button-1>", lambda _, k=key: self.filter(k), add="+")

    def filters(self):
        p = self.p
        row = ctk.CTkFrame(self, fg_color="transparent", height=29)
        row.pack(fill="x", padx=12)
        self.star = button(
            row,
            p,
            "",
            lambda: self.filter("All Pings" if self.tab == "Favorites" else "Favorites"),
            width=30,
            height=28,
            image=icon("heart", p.strong),
            tip="favorites",
        )
        self.star.pack(side="right", padx=(5, 0))
        self.read_all = button(
            row, p, "mark all read", self.mark_all_read, width=84, height=27,
            size=11, color=p.strong, text_color_disabled=p.muted,
            tip="Mark every saved ping as read, including hidden results",
        )
        self.read_all.pack(side="right", padx=(4, 0))
        search = ctk.CTkFrame(row, fg_color=p.card, corner_radius=12)
        search.pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(search, text="", image=icon("search", p.muted, 14), width=15, height=28).pack(
            side="left", padx=(9, 2)
        )
        self.entry = ctk.CTkEntry(
            search,
            placeholder_text="search pings",
            fg_color=p.card,
            text_color=p.ink,
            placeholder_text_color=p.muted,
            border_width=0,
            height=24,
            width=84,
            font=font(12),
        )
        self.reset_btn = button(
            search, p, "", self.reset, image=icon("x", p.muted, 13), width=23, height=23
        )
        self.entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        if self.app.search:
            self.entry.insert(0, self.app.search)
            self.reset_btn.pack(side="right", padx=(0, 3))
        for event in ("<KeyRelease>", "<<Paste>>", "<<Cut>>"):
            self.entry.bind(event, self.queue_search)

    def mark_all_read(self):
        count = self.app.db.mark_all_read()
        self.refresh()
        if count:
            self.app.notice("all caught up! ♡")

    def open_detail(self, record):
        if self.detail:
            return
        if self.search_job:
            self.after_cancel(self.search_job)
            self.do_search()
        self.scroll.pending = 0
        self.saved_y = self.scroll.canvas.canvasy(0)
        if not record.is_read:
            self.app.db.set_read(record.id, True)
            record = replace(record, is_read=True)
            self.update_counts()
        self.detail = Detail(self, record)
        self.detail.place(x=0, y=0, relwidth=1, relheight=1)
        self.detail.lift()
        self.detail.focus_set()

    def close_detail(self):
        if self.detail:
            self.detail.destroy()
            self.detail = None
            self.refresh()
            self.update_idletasks()
            self.scroll.canvas.yview_moveto(self.saved_y / max(1, self.scroll.body.winfo_height()))

    def scrolled(self, low, high):
        self.scroll._position(low, high)
        if self.has_more and not self.loading and float(high) > 0.94 and float(low) > 0:
            self.loading = True
            self.after_idle(self.load_next)

    def load_next(self):
        if self.has_more and not self.detail:
            self.more()
        self.loading = False

    def queue_search(self, _):
        if self.search_job:
            self.after_cancel(self.search_job)
        self.search_job = self.after(165, self.do_search)

    def do_search(self):
        self.search_job = None
        self.app.search = self.entry.get().strip()
        if self.entry.get():
            self.reset_btn.pack(side="right", padx=(0, 3))
        else:
            self.reset_btn.pack_forget()
        self.filter(self.tab)

    def reset(self):
        self.entry.delete(0, "end")
        self.do_search()
        self.entry.focus_set()

    def filter(self, tab):
        self.app.tab = self.tab = tab
        self.app.limit = PAGE
        self.scroll.top()
        self.refresh()

    def more(self):
        self.app.limit += PAGE
        self.refresh()

    def sync(self):
        app, p = self.app, self.p
        state = app.state_name()
        self.ghost.set(state)
        msg = {
            "awake": "ghostie is awake",
            "sleep": "ghostie is sleepy",
            "ping": "caught a little ping!",
            "error": "tap for access help",
        }[state]
        busy = app.status == "CHECKING"
        self.status.configure(
            text=app.flash.lower() or ("checking access..." if busy else msg),
            cursor="hand2" if state == "error" else "",
        )
        self.toggle.configure(
            image=icon("pause" if app.active else "play", p.ink, 15),
            state="disabled" if busy else "normal",
        )
        if app.demo:
            self.add_btn.configure(state="normal" if app.active else "disabled")
        if self.detail:
            self.detail.sync()

    def update_counts(self):
        stats = self.app.db.stats()
        self.total = stats[0]
        self.read_all.configure(state="normal" if stats[2] else "disabled")
        for label_widget, count in zip(self.numbers, stats):
            label_widget.configure(
                text=" " + str(count), font=font(16 if count < 1000 else 12, True)
            )

    def refresh(self):
        app, p = self.app, self.p
        self.update_counts()
        if self.detail:
            self.sync()
            return
        for name, (tile, bg) in self.tiles.items():
            tile.configure(border_color=p.line if self.tab == name else bg)
        self.star.configure(
            image=icon("loved" if self.tab == "Favorites" else "heart", p.strong, 17)
        )
        records = app.db.list(app.search, self.tab, app.limit + 1)
        if self.end:
            self.end.destroy()
            self.end = None
        # Reuse unchanged cards so a new ping or heart toggle doesn't redraw the list.
        kept = {}
        for n, record in enumerate(records[: app.limit]):
            card = self.cards.pop(record, None) or PingCard(self, record)
            card.grid(row=n, column=0, sticky="ew", padx=(1, 4), pady=0)
            kept[record] = card
        for card in self.cards.values():
            card.destroy()
        self.cards = kept
        if not records:
            self.empty()
        self.has_more = len(records) > app.limit
        self.sync()

    def empty(self):
        p = self.p
        self.end = ctk.CTkFrame(self.scroll.body, fg_color="transparent")
        self.end.grid(row=0, column=0, sticky="ew", pady=12)
        text = (
            "no matching pings"
            if self.app.search
            else {
                "All Pings": "no pings yet. it's peaceful here.",
                "Today": "no pings today",
                "Unread": "all caught up!",
                "Favorites": "no favorites yet",
            }[self.tab]
        )
        label(self.end, text, p.muted, 13).pack(pady=8)
        if not self.app.demo and not self.total:
            button(self.end, p, "Try demo mode", self.app.switch_demo, bg=p.hover).pack()
