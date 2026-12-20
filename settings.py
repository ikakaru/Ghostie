"""Validated local preferences and their editor."""

from __future__ import annotations

from dataclasses import asdict, dataclass, fields, replace
import json
from pathlib import Path
import tempfile
import tkinter as tk
from tkinter import messagebox

import customtkinter as ctk

from startup import get_startup, set_startup
from mascot import OUTFITS
from themes import THEMES
from utils import Scroll, button, font, icon, label

SOURCES = ("Any Discord", "Discord", "Discord PTB", "Discord Canary")
MODES = ("Direct only", "Likely mentions", "All Discord")
KEEP = {"Forever": 0, "7 days": 7, "30 days": 30, "90 days": 90, "1 year": 365}


@dataclass(frozen=True, slots=True)
class Preferences:
    name: str = "Karu"
    aliases: str = ""
    source: str = SOURCES[0]
    mode: str = MODES[1]
    groups: bool = False
    auto_monitor: bool = True
    startup: bool = False
    tray: bool = True
    sound: bool = False
    animations: bool = True
    topmost: bool = False
    left: int = -100000
    top: int = -100000
    retention: str = "Forever"
    theme: str = "Strawberry Milk"
    outfit: str = "Classic"

    @property
    def tags(self):
        return (self.name, *self.aliases.split(","))

    def save(self, path: Path):
        path.parent.mkdir(exist_ok=True, parents=True)
        tmp = tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False)
        try:
            with tmp:
                json.dump(asdict(self), tmp, ensure_ascii=False, indent=2)
            Path(tmp.name).replace(path)
        finally:
            Path(tmp.name).unlink(missing_ok=True)

    @classmethod
    def load(cls, path: Path):
        if not path.exists():
            obj = cls()
            obj.save(path)
            return obj
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("Invalid settings")
        allowed = {
            "source": SOURCES, "mode": MODES, "retention": KEEP, "theme": THEMES, "outfit": OUTFITS
        }
        values = {}
        for field in fields(cls):
            v = raw.get(field.name, field.default)
            if type(v) is not type(field.default):
                raise ValueError("Invalid preference type")
            if field.name in allowed and v not in allowed[field.name]:
                raise ValueError("Unknown preference")
            values[field.name] = v
        if not values["name"].strip() or len(values["name"]) > 32 or len(values["aliases"]) > 500:
            raise ValueError("Invalid name")
        return cls(**values)


class SettingsView(ctk.CTkFrame):
    def __init__(self, app):
        self.app, self.p = app, app.p
        p = self.p
        super().__init__(app, fg_color=p.bg, corner_radius=0)
        self.inputs = {}
        self.startup_before = None
        head = ctk.CTkFrame(self, fg_color="transparent")
        head.pack(fill="x", padx=17, pady=(13, 10))
        button(
            head,
            p,
            "",
            app.back,
            image=icon("back", p.ink),
            bg=p.card,
            width=34,
            height=34,
            tip="Back without saving",
        ).pack(side="left")
        heading = label(head, "Settings ♡", p.ink, 18, True)
        app.draggable(head, heading)
        heading.pack(side="left", padx=12)
        self.save_btn = button(
            head, p, "Save", self.save, bg=p.selected, color=p.strong, width=76, height=34
        )
        self.save_btn.pack(side="right")
        self.scroll = Scroll(self, p, app.prefs.animations)
        self.scroll.pack(fill="both", expand=True, padx=(16, 6))
        self.scroll.body.grid_columnconfigure(0, weight=1)

        self.section("Make it yours")
        self.entry("name", "Display name")
        self.options("theme", "Theme", THEMES)
        self.options("outfit", "Mascot outfit", OUTFITS)
        self.toggle("animations", "Animate Ghostie")
        self.toggle("sound", "Play a chime for new pings")

        self.section("Notifications")
        self.access = self.note("")
        if not app.demo:
            row = self.row()
            button(row, p, "Check access", app.check_now, bg=p.selected, width=108).pack(
                side="left"
            )
            button(row, p, "Windows privacy", app.privacy, bg=p.hover, width=116).pack(side="right")
        self.options("source", "Source", SOURCES)
        self.options("mode", "Capture", MODES)
        self.entry("aliases", "Extra names")
        self.note(
            "Ghostie looks for @your display name and any extra names you add, separated by commas."
        )
        self.toggle("groups", "Include @everyone and @here")
        self.note(
            "Direct only looks for your names. Likely mentions also checks “mentioned you” and optional group tags. All Discord saves other Discord notifications too, including DMs, as Possible."
        )
        self.section("On your desktop")
        self.toggle("auto_monitor", "Start monitoring when Ghostie opens")
        self.launch = self.toggle("startup", "Launch on Windows startup")
        self.launch.configure(state="disabled")
        self.launch_note = self.note(
            "Checking startup setting…" if not app.demo else "Startup is available in live mode."
        )
        if not app.demo:
            get_startup(app, self.startup_ready)
        self.toggle("tray", "Show system tray icon")
        self.toggle("topmost", "Always on top")

        self.section("Sample data" if app.demo else "Local history")
        self.options("retention", "Keep pings", KEEP)
        self.note(
            "Automatic cleanup includes favorites. Exports contain private messages in plain text."
        )
        row = self.row()
        for ext in ("CSV", "JSON"):
            button(
                row, p, f"Export {ext}", lambda e=ext: app.export(e), bg=p.hover, height=34
            ).pack(side="left", expand=True, fill="x", padx=2)
        button(
            self.row(),
            p,
            "Clear all pings…",
            app.clear,
            color=p.danger,
            border_width=1,
            border_color=p.line,
            height=34,
        ).pack(fill="x")
        self.section("About Ghostie")
        self.note(
            "Ghostie can only save what Windows shows while monitoring. A capture can’t confirm a deletion or edit. Everything stays on this PC unless you share an export."
        )
        button(
            self.row(),
            p,
            "Leave demo" if app.demo else "Try demo mode",
            app.switch_demo,
            bg=p.selected,
            height=34,
        ).pack(fill="x")
        self.note(
            "Switching modes discards unsaved settings. Demo mode uses its own data and never listens to Windows."
        )
        button(self.scroll.body, p, "Quit Ghostie", app.quit_app, color=p.strong, height=36).grid(
            sticky="ew", pady=(0, 14)
        )
        self.sync()

    def section(self, title):
        self.box = ctk.CTkFrame(self.scroll.body, fg_color=self.p.card, corner_radius=20)
        self.box.grid(sticky="ew", pady=(0, 12), padx=(0, 3))
        label(self.box, title, self.p.strong, 16, True).pack(anchor="w", padx=16, pady=(12, 5))
        ctk.CTkFrame(self.box, fg_color="transparent", height=8).pack(side="bottom")

    def row(self):
        r = ctk.CTkFrame(self.box, fg_color="transparent", height=1)
        r.pack(fill="x", padx=15, pady=5)
        return r

    def note(self, text):
        wrap = label(self.row(), text, self.p.muted, 12, justify="left", anchor="w", wraplength=229)
        wrap.pack(fill="x")
        return wrap

    def variable(self, key):
        value = getattr(self.app.prefs, key)
        var = tk.BooleanVar if isinstance(value, bool) else tk.StringVar
        self.inputs[key] = var(master=self, value=value)
        return self.inputs[key]

    def entry(self, key, title):
        p, row = self.p, self.row()
        label(row, title, p.ink, 13, True).pack(side="left")
        ctk.CTkEntry(
            row,
            width=148,
            height=32,
            textvariable=self.variable(key),
            font=font(),
            border_color=p.line,
            fg_color=p.bg,
            text_color=p.ink,
            border_width=1,
            corner_radius=11,
        ).pack(side="right")

    def options(self, key, title, choices):
        p, row = self.p, self.row()
        label(row, title, p.ink, 13, True).pack(side="left")
        ctk.CTkOptionMenu(
            row,
            width=148,
            height=32,
            values=list(choices),
            font=font(),
            variable=self.variable(key),
            fg_color=p.bg,
            text_color=p.ink,
            button_color=p.selected,
            button_hover_color=p.line,
            corner_radius=11,
            dropdown_text_color=p.ink,
            dropdown_fg_color=p.card,
            dropdown_hover_color=p.hover,
            dropdown_font=font(),
        ).pack(side="right")

    def toggle(self, key, title):
        p, row = self.p, self.row()
        label(row, title, p.ink, 13, wraplength=175, justify="left").pack(side="left")
        w = ctk.CTkSwitch(
            row,
            text="",
            width=42,
            switch_width=40,
            switch_height=22,
            variable=self.variable(key),
            fg_color=p.line,
            progress_color=p.accent,
            button_color=p.ink,
            button_hover_color=p.muted,
            border_width=3,
        )
        w.pack(side="right")
        return w

    def startup_ready(self, enabled, error):
        if not self.winfo_exists():
            return
        self.launch_note.configure(text=error or "Windows can also manage this in Apps → Startup.")
        if not error:
            self.startup_before = enabled
            self.inputs["startup"].set(enabled)
            self.launch.configure(state="normal")

    def sync(self):
        self.access.configure(text=self.app.access_info())

    def save(self):
        values = {
            k: v.get().strip() if isinstance(v, tk.StringVar) else v.get()
            for k, v in self.inputs.items()
        }
        if not 1 <= len(values["name"]) <= 32 or len(values["aliases"]) > 500:
            messagebox.showinfo(
                "Check your names",
                "Use 1–32 characters for your name and up to 500 for extra names.",
                parent=self.app,
            )
            return
        prefs = replace(self.app.prefs, **values)
        days = KEEP[prefs.retention]
        old = KEEP[self.app.prefs.retention]
        if days and (not old or old > days):
            if not messagebox.askyesno(
                "Shorten history?",
                f"Remove all pings older than {days} days now, including favorites?",
                parent=self.app,
            ):
                return

        def finish(enabled, error):
            if not self.winfo_exists():
                return
            self.save_btn.configure(state="normal")
            if error:
                messagebox.showwarning("Windows startup", error, parent=self.app)
                self.inputs["startup"].set(enabled)
                return
            self.app.save_prefs(prefs)

        if self.startup_before is not None and prefs.startup != self.startup_before:
            self.save_btn.configure(state="disabled")
            set_startup(self.app, prefs.startup, finish)
        else:
            finish(prefs.startup, None)
