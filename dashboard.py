"""Dashboard presentation. The application owns the listener and the database."""

from __future__ import annotations

from datetime import datetime
from tkinter import messagebox
import zlib

import customtkinter as ctk

from mascot import Mascot, MESSAGES
from utils import Scroll, asset, button, font, icon, label, wordmark

TABS = ("All Pings", "Unread", "Favorites")
PAGE = 10


def short(text, limit):
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def stamp(when):
    local = when.astimezone()
    today = datetime.now().date()
    prefix = (
        "Today"
        if local.date() == today
        else local.strftime("%b %d" if local.year == today.year else "%d %b %Y")
    )
    return prefix + " · " + local.strftime("%I:%M %p").lstrip("0")


class PingCard(ctk.CTkFrame):
    def __init__(self, page, record):
        self.page, self.record = page, record
        p = page.p
        super().__init__(page.scroll.body, fg_color=p.card, corner_radius=19, width=1, height=1)
        self.grid_columnconfigure(1, weight=1)
        who = record.sender or record.title or record.source
        avatar = ("bunny", "cat", "bear", "chick", "frog")[zlib.crc32(who.encode()) % 5]
        ctk.CTkLabel(self, text="", image=asset("icons/" + avatar, 37), width=37, height=37).grid(
            row=0, column=0, rowspan=2, padx=(13, 10), pady=(11, 1), sticky="n"
        )
        label(self, who, p.ink, 14, True, anchor="w", justify="left", wraplength=176, width=1).grid(
            row=0, column=1, sticky="ew", pady=(10, 0)
        )
        label(self, stamp(record.created), p.muted, 11).grid(
            row=0, column=2, sticky="ne", padx=(5, 14), pady=(12, 0)
        )
        meta = "  ·  ".join(
            v for v in [record.server, "#" + record.channel if record.channel else None] if v
        )
        label(
            self,
            meta or record.source,
            p.muted,
            12,
            anchor="w",
            width=1,
            justify="left",
            wraplength=256,
        ).grid(row=1, column=1, columnspan=2, sticky="ew", padx=(0, 14))
        self.body = label(
            self, record.content, p.ink, 14, anchor="w", justify="left", wraplength=310, width=1
        )
        self.body.grid(row=2, column=0, columnspan=3, sticky="ew", padx=16, pady=(7, 6))
        self.last_width = 0
        self.bind("<Configure>", self._fit, add="+")
        row = ctk.CTkFrame(self, fg_color="transparent", height=1)
        row.grid(row=3, column=0, columnspan=3, sticky="ew", padx=(12, 10), pady=(0, 8))
        button(
            row,
            p,
            "Read" if record.is_read else "●  Unread",
            self.read,
            color=p.muted if record.is_read else p.strong,
            bg=p.bg if record.is_read else p.hover,
            width=60 if record.is_read else 74,
            height=24,
            size=11,
            tip="Mark unread" if record.is_read else "Mark as read",
        ).pack(side="left")
        label(row, "Captured · " + record.classification, p.muted, 11).pack(side="left", padx=8)
        for glyph, action, tip in [
            ("trash", self.delete, "Delete local copy"),
            ("copy", self.copy, "Copy message"),
            (
                "loved" if record.favorite else "heart",
                self.favorite,
                "Unfavorite" if record.favorite else "Favorite",
            ),
        ]:
            color = p.accent if glyph in ("heart", "loved") else p.muted
            button(
                row, p, "", action, image=icon(glyph, color, 18), width=30, height=28, tip=tip
            ).pack(side="right", padx=1)

    def _fit(self, event):
        width = round(event.width / self._get_widget_scaling()) - 34
        if width > 120 and abs(width - self.last_width) > 2:
            self.last_width = width
            self.body.configure(wraplength=width)

    def favorite(self):
        self.page.app.db.set_favorite(self.record.id, not self.record.favorite)
        self.page.refresh()

    def read(self):
        self.page.app.db.set_read(self.record.id, not self.record.is_read)
        self.page.refresh()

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
            self.page.refresh()


class Dashboard(ctk.CTkFrame):
    def __init__(self, app):
        self.app, self.p = app, app.p
        p = self.p
        super().__init__(app, fg_color=p.bg, corner_radius=0)
        self.tab = app.tab
        self.search_job = None
        self.cards = {}
        self.end = None
        self.total = 0
        self.header()
        self.greeting()
        self.stats_bar()
        self.filters()
        self.warning = ctk.CTkFrame(self, fg_color=p.hover, corner_radius=14)
        self.reason = label(
            self.warning, "", p.strong, 12, anchor="w", justify="left", wraplength=260
        )
        self.reason.pack(side="left", padx=12, pady=8)
        button(self.warning, p, "Help", app.help_access, bg=p.card, width=58, height=27).pack(
            side="right", padx=10
        )
        self.scroll = Scroll(self, p, app.prefs.animations)
        self.scroll.pack(fill="both", expand=True, padx=(17, 6))
        self.scroll.body.grid_columnconfigure(0, weight=1)
        self.refresh()

    def header(self):
        app, p = self.app, self.p
        if app.demo:
            strip = ctk.CTkFrame(self, fg_color=p.lilac, corner_radius=0, height=34)
            strip.pack(fill="x")
            label(strip, "DEMO  •  Sample pings", p.ink, 12, True).pack(
                side="left", padx=(18, 5), pady=6
            )
            button(strip, p, "Exit demo", app.switch_demo, width=77, height=24, size=12).pack(
                side="right", padx=(4, 12)
            )
            self.add_btn = button(
                strip, p, "+ Ping", app.sample, bg=p.card, width=70, height=24, size=12
            )
            self.add_btn.pack(side="right")
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", padx=19, pady=(13, 0))
        bar.grid_columnconfigure(0, weight=1)
        logo = wordmark(p.ink, p.accent)
        ctk.CTkLabel(bar, text="", image=logo, height=36).grid(row=0, column=0, sticky="w")
        label(bar, "little ghost, big memory.", p.muted, 12, True).grid(
            row=1, column=0, sticky="w", padx=(2, 0)
        )
        self.toggle = button(bar, p, "Pause", app.toggle, bg=p.card, width=88, height=34, size=12)
        self.toggle.grid(row=0, column=1, rowspan=2, padx=(0, 9))
        button(
            bar,
            p,
            "",
            app.settings,
            image=icon("gear", p.ink, 20),
            bg=p.card,
            width=36,
            height=36,
            tip="Settings",
        ).grid(row=0, column=2, rowspan=2)

    def greeting(self):
        app, p = self.app, self.p
        hero = ctk.CTkFrame(self, fg_color="transparent")
        hero.pack(fill="x", padx=(12, 19), pady=(2, 6))
        hero.grid_columnconfigure(1, weight=1)
        self.ghost = Mascot(hero, p, app.prefs.animations)
        self.ghost.grid(row=0, column=0)
        bubble = ctk.CTkFrame(hero, fg_color=p.card, corner_radius=21, width=1)
        bubble.grid(row=0, column=1, sticky="ew", padx=(4, 0))
        label(bubble, f"Hello, {short(app.prefs.name, 16)}!", p.ink, 17, True, anchor="w").pack(
            anchor="w", padx=16, pady=(9, 0)
        )
        self.greeting_text = label(
            bubble, "", p.ink, 13, justify="left", anchor="w", wraplength=200
        )
        self.greeting_text.pack(anchor="w", padx=16, pady=(1, 3))
        self.status_label = label(bubble, "", p.green, 12, True, anchor="w")
        self.status_label.pack(anchor="w", padx=16, pady=(0, 10))

    def stats_bar(self):
        p = self.p
        area = ctk.CTkFrame(self, fg_color="transparent")
        area.pack(fill="x", padx=14)
        self.numbers = []
        for n, (title, symbol, bg) in enumerate(
            [
                ("Total Pings", "letter", p.pink),
                ("Today's Pings", "tulip", p.mint),
                ("Unread Pings", "bow", p.lilac),
            ]
        ):
            area.grid_columnconfigure(n, weight=1, uniform="stat")
            card = ctk.CTkFrame(area, fg_color=bg, corner_radius=17)
            card.grid(row=0, column=n, sticky="ew", padx=4)
            center = ctk.CTkFrame(card, fg_color="transparent")
            center.pack(pady=(8, 1))
            ctk.CTkLabel(
                center, text="", image=asset("icons/" + symbol, 28), width=28, height=28
            ).pack(side="left", padx=(0, 7))
            number = label(center, "0", p.ink, 21, True)
            number.pack(side="left")
            self.numbers.append(number)
            label(card, title, p.ink, 12, True).pack(pady=(0, 9))

    def filters(self):
        p = self.p
        search = ctk.CTkFrame(self, fg_color=p.card, corner_radius=18, height=38)
        search.pack(fill="x", padx=18, pady=(13, 8))
        ctk.CTkLabel(search, text="", image=icon("search", p.muted, 18), width=20, height=20).pack(
            side="left", padx=(13, 4), pady=8
        )
        self.entry = ctk.CTkEntry(
            search,
            placeholder_text="Search your pings…",
            fg_color=p.card,
            text_color=p.ink,
            placeholder_text_color=p.muted,
            border_width=0,
            height=30,
            corner_radius=0,
            font=font(13),
        )
        self.reset_btn = button(
            search, p, "", self.reset, image=icon("x", p.muted, 15), width=26, height=26
        )
        self.entry.pack(side="left", fill="x", expand=True, padx=(2, 12))
        if self.app.search:
            self.entry.insert(0, self.app.search)
            self.reset_btn.pack(side="right", padx=(0, 7))
        self.entry.bind("<KeyRelease>", self.queue_search)
        self.entry.bind("<<Paste>>", self.queue_search)
        self.entry.bind("<<Cut>>", self.queue_search)
        tabs = ctk.CTkFrame(self, fg_color="transparent")
        tabs.pack(fill="x", padx=18, pady=(0, 9))
        self.tabs = {}
        for n, (text, glyph) in enumerate(zip(TABS, ("mail", "unread", "heart"))):
            tabs.grid_columnconfigure(n, weight=1, uniform="tab")
            self.tabs[text] = b = button(
                tabs,
                p,
                text,
                lambda t=text: self.filter(t),
                image=icon(glyph, p.ink, 16),
                size=13,
                height=32,
            )
            b.grid(row=0, column=n, sticky="ew")

    def queue_search(self, _):
        if self.search_job:
            self.after_cancel(self.search_job)
        self.search_job = self.after(165, self.do_search)

    def do_search(self):
        self.search_job = None
        self.app.search = self.entry.get().strip()
        if self.entry.get():
            self.reset_btn.pack(side="right", padx=(0, 7))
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
        self.ghost.set("empty" if not self.total and state == "awake" else state)
        active = app.active
        busy = app.status == "CHECKING"
        error = state == "error"
        if app.demo:
            self.add_btn.configure(state="normal" if active else "disabled")
        self.toggle.configure(
            text="Wait…" if busy else "Pause" if active else "Retry" if error else "Resume",
            state="disabled" if busy else "normal",
            image=icon("pause" if active else "play", p.ink, 14),
        )
        text = "I'm watching over your\npings for you!"
        if not active:
            text = (
                "Checking notification access…"
                if busy
                else "I can’t watch for new pings yet."
                if error
                else "Your saved pings are here when you need them."
            )
        elif app.demo:
            text = "I'm watching over your\nsample pings!"
        self.greeting_text.configure(text=text)
        self.status_label.configure(
            text=app.flash or MESSAGES[state],
            text_color=p.strong if error or app.flash else p.green if active else p.muted,
        )
        if error:
            self.reason.configure(text=app.access_info())
            self.warning.pack(fill="x", padx=18, pady=(0, 9), before=self.scroll)
        else:
            self.warning.pack_forget()

    def refresh(self):
        app, p = self.app, self.p
        stats = app.db.stats()
        self.total = stats[0]
        for widget, count in zip(self.numbers, stats):
            widget.configure(text=str(count), font=font(21 if count < 10000 else 14, True))
        for name, btn in self.tabs.items():
            btn.configure(
                fg_color=p.selected if name == self.tab else "transparent",
                text_color=p.strong if name == self.tab else p.ink,
            )
        records = app.db.list(app.search, self.tab, app.limit + 1)
        if self.end:
            self.end.destroy()
            self.end = None
        # Reuse unchanged cards so a new ping or heart toggle doesn't redraw the list.
        kept = {}
        for n, record in enumerate(records[: app.limit]):
            card = self.cards.pop(record, None) or PingCard(self, record)
            card.grid(row=n, column=0, sticky="ew", padx=(1, 4), pady=(0, 10))
            kept[record] = card
        for card in self.cards.values():
            card.destroy()
        self.cards = kept
        if not records:
            self.empty()
        elif len(records) > app.limit:
            self.end = button(self.scroll.body, p, "Show more", self.more, bg=p.card, height=34)
            self.end.grid(row=app.limit, column=0, pady=(2, 14))
        self.sync()

    def empty(self):
        app, p = self.app, self.p
        self.end = panel = ctk.CTkFrame(self.scroll.body, fg_color=p.card, corner_radius=20)
        panel.grid(row=0, column=0, sticky="ew", padx=(1, 4), pady=(0, 10))
        ctk.CTkLabel(panel, text="", image=asset("icons/letter", 50), height=50).pack(pady=(18, 6))
        if app.search:
            title, body = "No matching pings", "Try another name, channel, or word."
        elif self.tab == "Favorites":
            title, body = "A place for your favorites", "Tap the heart on a ping to keep it here."
        elif self.tab == "Unread":
            title, body = "All caught up!", "You have no unread pings."
        else:
            title = MESSAGES["empty"]
            body = (
                "Add a sample with + Ping."
                if app.demo
                else "New matching Discord notifications will appear here. Only visible Windows alerts can be captured."
            )
        label(panel, title, p.ink, 15, True).pack()
        label(panel, body, p.muted, 13, wraplength=290, justify="center").pack(pady=(5, 15))
        if not app.demo and not self.total:
            button(
                panel,
                p,
                "Try demo mode",
                app.switch_demo,
                bg=p.hover,
                color=p.strong,
                width=139,
                height=32,
            ).pack(pady=(0, 19))
