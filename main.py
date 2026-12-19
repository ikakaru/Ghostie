"""Ghostie ♡ — Little Ghost, Big Memory."""

from __future__ import annotations

import argparse
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
import os
from pathlib import Path
import queue
import sqlite3
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox

import customtkinter as ctk

from config import ASSETS, DATA, EXPORTS, TITLE
from dashboard import Dashboard, PAGE
from database import Database
from instance import Instance
from mention_detector import detect, is_discord
from notification_listener import Monitor, Toast, access_status, error_code, request_access
from settings import KEEP, Preferences, SettingsView
from themes import THEMES
from tray_manager import TrayManager

SAMPLES = (
    ("Mika", "Cloud Club", "art-corner", "I finished the little ghost stickers! ♡"),
    ("Yuki", "Tea Garden", "cozy-chat", "Want to join us for a movie tonight?"),
    ("Ren", "Cloud Club", "playlists", "This song reminded me of you ✨"),
    ("Nori", "Moon Café", "game-night", "We saved you a spot by the window."),
    ("Hana", "Tea Garden", "plants", "Look, the first tulip just opened!"),
    ("Sora", "Moon Café", "baking", "The strawberry rolls are ready!"),
)


def example(number, name, minutes=0):
    sender, server, channel, body = SAMPLES[number % len(SAMPLES)]
    when = datetime.now(timezone.utc) - timedelta(minutes=minutes)
    toast = Toast(
        "Discord",
        "",
        number,
        when,
        f"{sender} (#{channel}, {server})",
        f"@{name} {body}" if number != 3 else body,
    )
    return detect(toast, (name,), "All Discord")


class Ghostie(ctk.CTk):
    def __init__(self, demo=False, *, data=DATA, use_tray=True, instance=None):
        super().__init__()
        self.data = data
        self.instance = instance
        self.monitor = self.tray = self.view = None
        self.events = queue.SimpleQueue()
        self.session = 0
        self.exiting = self.hidden = False
        self.flash_job = self.bounce_job = None
        self.flash = ""
        self.bounce = False
        self.exports = set()
        self.iconbitmap(str(ASSETS / "icons/ghostie.ico"))
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.minsize(380, 510)
        height = min(720, round(self.winfo_screenheight() / self._get_window_scaling()) - 95)
        self.geometry(f"420x{max(510, height)}")
        self.bind("<Unmap>", self.on_minimize, add="+")
        self.bind("<MouseWheel>", lambda e: self.view.scroll.wheel(e) if self.view else None)
        self.bind("<Control-f>", self._focus_search)
        self.bind("<Control-comma>", lambda _: self.settings())
        self.bind("<Control-q>", lambda _: self.quit_app())
        self.bind("<Escape>", self._escape)
        self.load_mode(demo)
        if use_tray:
            self.tray = TrayManager(lambda action: self.events.put(("tray", action)))
        self.after(90, self.dispatch)
        self.after(60_000, self.maintenance)

    @property
    def active(self):
        return self.status == "RUNNING"

    def load_mode(self, demo):
        self.demo = demo
        self.pref_path = self.data / ("demo-settings.json" if demo else "settings.json")
        try:
            self.prefs = Preferences.load(self.pref_path)
        except (ValueError, UnicodeError):
            # Fail closed. Never start monitoring if we cannot read the user's wishes.
            self.prefs = Preferences(auto_monitor=False)
            self.after(
                250,
                lambda: messagebox.showwarning(
                    "Settings need attention",
                    "Settings could not be read. Monitoring is paused. Save your preferences to replace the invalid file.",
                    parent=self,
                ),
            )
        self.title(TITLE + ("   [Demo]" if demo else ""))
        self.db = Database(Path(":memory:") if demo else self.data / "mentions.db")
        self.number = len(SAMPLES)
        if demo:
            for n, minutes in enumerate([2, 26, 73, 520, 1600, 3100]):
                self.db.insert(
                    replace(
                        example(n, self.prefs.name, minutes), is_read=n >= 2, favorite=n in (1, 4)
                    )
                )
        self.db.prune(KEEP[self.prefs.retention])
        self.last_day = date.today()
        self.search, self.tab, self.limit = "", "All Pings", PAGE
        self.status, self.detail = "PAUSED", ""
        self.apply_theme()
        self.back()
        if self.prefs.auto_monitor:
            self.check_now()
        else:
            self.sync()

    def apply_theme(self):
        self.p = THEMES[self.prefs.theme]
        ctk.set_appearance_mode("dark" if self.prefs.theme == "Midnight Ghost" else "light")
        self.configure(fg_color=self.p.bg)
        self.attributes("-topmost", self.prefs.topmost)

    def switch_demo(self):
        if self.demo and not messagebox.askokcancel(
            "Leave demo?",
            "Sample pings will reset. Live mode uses your saved monitoring preferences.",
            parent=self,
        ):
            return
        self.invalidate()
        previous = self.db
        try:
            self.load_mode(not self.demo)
        except (OSError, sqlite3.Error):
            self.db = previous
            messagebox.showerror(
                "Couldn’t switch modes",
                "Check the data folder permissions, then reopen Ghostie.",
                parent=self,
            )
            self.quit_app()
            return
        previous.close()

    def _focus_search(self, _):
        if isinstance(self.view, Dashboard):
            self.view.entry.focus_set()

    def _escape(self, _):
        if isinstance(self.view, SettingsView):
            self.back()
        elif self.view.entry.get():
            self.view.reset()

    def change_page(self, page):
        if self.view:
            self.view.destroy()
        self.view = page(self)
        self.view.pack(fill="both", expand=True)

    def back(self):
        self.change_page(Dashboard)

    def settings(self):
        if not isinstance(self.view, SettingsView):
            self.change_page(SettingsView)

    def save_prefs(self, prefs):
        previous = self.prefs
        prefs.save(self.pref_path)
        self.prefs = prefs
        self.db.prune(KEEP[prefs.retention])
        self.apply_theme()
        self.back()
        if (
            self.active
            and not self.demo
            and (previous.source, previous.mode, previous.tags, previous.groups)
            != (prefs.source, prefs.mode, prefs.tags, prefs.groups)
        ):
            self.check_now()
        self.notice("Settings saved ♡")

    def state_name(self):
        if self.status in ("ERROR", "UNSPECIFIED", "DENIED"):
            return "error"
        if not self.active:
            return "sleep"
        return "ping" if self.bounce else "awake"

    def sync(self):
        if self.view:
            self.view.sync()
        if self.tray:
            state = "tray" if self.active and self.hidden and not self.demo else self.state_name()
            self.tray.update(self.active, state, self.demo)

    def refresh(self):
        if isinstance(self.view, Dashboard):
            self.view.refresh()
        self.sync()

    def notice(self, message=""):
        if self.flash_job:
            self.after_cancel(self.flash_job)
        self.flash = message
        self.flash_job = self.after(2000, self.notice) if message else None
        self.sync()

    def invalidate(self):
        self.session += 1
        if self.monitor:
            self.monitor.stop()
            self.monitor = None
        for job in (self.flash_job, self.bounce_job):
            if job:
                self.after_cancel(job)
        self.bounce_job = self.flash_job = None
        self.flash, self.bounce = "", False

    def toggle(self):
        if self.active or self.status == "CHECKING":
            self.invalidate()
            self.status, self.detail = "PAUSED", ""
            self.sync()
        else:
            if self.hidden and not self.demo and self.status != "PAUSED":
                self.restore()
            self.check_now()

    def check_now(self):
        """Start a fresh session. No old or paused toasts are backfilled."""
        self.invalidate()
        session = self.session
        if self.demo:
            self.status, self.detail = "RUNNING", "Demo"
            self.sync()
            return
        self.status, self.detail = "CHECKING", ""
        self.sync()

        def check():
            if self.session != session or self.exiting:
                return
            try:
                access = access_status()
            except Exception as exc:
                self.permission(session, "ERROR", error_code(exc))
                return
            if access == "ALLOWED":
                self.permission(session, access, "")
            else:
                request_access(
                    self, lambda result, detail: self.permission(session, result, detail)
                )

        self.after(180, check)

    def permission(self, session, access, detail):
        if self.session != session or self.exiting:
            return
        if access != "ALLOWED":
            self.status, self.detail = access, detail
            self.sync()
            return
        prefs, db = self.prefs, self.db

        def capture(toast):
            record = detect(toast, prefs.tags, prefs.mode, prefs.groups)
            if record and self.session == session and db.insert(record):
                self.events.put(("ping", session))

        self.monitor = Monitor(
            lambda name, app_id: is_discord(name, app_id, prefs.source),
            capture,
            lambda status, detail: self.events.put(("status", session, status, detail)),
        )
        self.monitor.start()

    def access_info(self):
        if self.demo:
            return "Demo mode uses sample data. Windows notifications are off."
        if self.status == "RUNNING":
            return f"Windows access allowed ({self.detail.lower()}). Only new matching Discord alerts are saved."
        if self.status == "DENIED":
            return "Windows denied access. Allow notifications in Privacy settings, then retry."
        if self.status == "UNSPECIFIED":
            return "Windows needs your permission. Retry and choose Allow to start."
        if self.status == "ERROR":
            return (
                f"Monitoring stopped ({self.detail}). Check access and local storage, then retry."
            )
        if self.status == "CHECKING":
            return "Checking Windows notification access…"
        return "Monitoring is paused. Check access to resume."

    def privacy(self):
        try:
            os.startfile("ms-settings:privacy-notifications")
        except (AttributeError, OSError):
            messagebox.showinfo(
                "Windows settings",
                "Open Settings → Privacy & security → Notifications.",
                parent=self,
            )

    def help_access(self):
        if messagebox.askyesno(
            "Notification access",
            self.access_info()
            + "\n\nOpen Windows Settings → Privacy & security → Notifications and allow app notification access. "
            "If Ghostie isn’t listed, use the registered Start menu app. Check Discord desktop alerts and Windows notification settings too."
            "\n\nOpen Windows privacy settings now?",
            parent=self,
        ):
            self.privacy()

    def sample(self):
        if self.demo and self.active:
            self.db.insert(example(self.number, self.prefs.name))
            self.number += 1
            self.ping()

    def ping(self):
        if self.bounce_job:
            self.after_cancel(self.bounce_job)
        self.bounce = True
        self.bounce_job = self.after(2600, self.settle)
        if self.prefs.sound:
            try:
                import winsound

                winsound.PlaySound(
                    str(ASSETS / "sounds/ping.wav"),
                    winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT,
                )
            except (ImportError, RuntimeError):
                self.notice("Chime unavailable")
        self.refresh()

    def settle(self):
        self.bounce = False
        self.bounce_job = None
        self.sync()

    def dispatch(self):
        ping = False
        try:
            if self.instance and self.instance.requested():
                self.restore()
            for _ in range(100):
                if self.exiting or self.events.empty():
                    break
                kind, *args = self.events.get_nowait()
                if kind == "tray":
                    self.tray_event(*args)
                elif kind == "export":
                    self.export_done(*args)
                elif args[0] == self.session:
                    if kind == "status":
                        self.status, self.detail = args[1:]
                        self.sync()
                        if self.hidden and not self.active:
                            self.restore()
                    elif kind == "ping":
                        ping = True
            if ping and not self.exiting:
                self.ping()
        finally:
            if not self.exiting:
                self.after(120 if not self.hidden else 350, self.dispatch)

    def maintenance(self):
        try:
            if self.last_day != date.today():
                self.db.prune(KEEP[self.prefs.retention])
                self.last_day = date.today()
                self.refresh()
        finally:
            self.after(60_000, self.maintenance)

    def clear(self):
        label = "sample pings" if self.demo else "captured pings"
        if messagebox.askyesno(
            "Clear local history?",
            f"Remove all {label}, including favorites? This can’t be undone. Existing exports will remain.",
            parent=self,
        ):
            self.db.clear()
            self.refresh()
            messagebox.showinfo("Local history", "All local pings were cleared.", parent=self)

    def export(self, ext):
        EXPORTS.mkdir(parents=True, exist_ok=True)
        suffix = "." + ext.lower()
        name = "Ghostie-demo" if self.demo else "Ghostie"
        filename = filedialog.asksaveasfilename(
            parent=self,
            title="Export all pings",
            initialdir=str(EXPORTS),
            initialfile=f"{name}-{date.today()}{suffix}",
            defaultextension=suffix,
            filetypes=[(ext, "*" + suffix)],
        )
        if not filename:
            return
        path = Path(filename)
        if path.suffix.lower() != suffix or path.resolve() in {
            self.pref_path.resolve(),
            (self.data / "settings.json").resolve(),
            (self.data / "demo-settings.json").resolve(),
        }:
            messagebox.showwarning(
                "Choose another name", f"Choose a new {suffix} file for your export.", parent=self
            )
            return
        db = self.db

        def write():
            try:
                count = db.export(path)
            except (OSError, sqlite3.Error, ValueError):
                count = None
            self.events.put(("export", threading.current_thread(), count))

        thread = threading.Thread(target=write, name="Ghostie export")
        self.exports.add(thread)
        thread.start()

    def export_done(self, thread, count):
        self.exports.discard(thread)
        if count is None:
            messagebox.showerror(
                "Export failed", "Check the destination and available space.", parent=self
            )
        else:
            messagebox.showinfo(
                "Export complete",
                f"Saved {count} pings. Keep your export somewhere private.",
                parent=self,
            )

    def tray_event(self, action):
        if action == "quit":
            self.quit_app()
        elif action == "open":
            self.restore()
        elif action == "toggle":
            self.toggle()
        elif action == "ready":
            self.sync()
        elif action == "failed":
            if self.hidden:
                self.restore()
            self.notice("Tray unavailable")

    def restore(self):
        self.hidden = False
        self.deiconify()
        self.lift()
        self.focus_force()
        self.sync()

    def hide(self):
        if self.prefs.tray and self.tray and self.tray.ready.is_set():
            self.hidden = True
            self.withdraw()
            self.sync()
            return True
        return False

    def on_minimize(self, event):
        if event.widget is self and not self.exiting and self.state() == "iconic":
            self.after_idle(lambda: self.hide() if self.state() == "iconic" else None)

    def on_close(self):
        if not self.hide():
            self.quit_app()

    def quit_app(self):
        if self.exiting:
            return
        self.exiting = True
        self.invalidate()
        if self.tray:
            self.tray.stop()
        self.finish_close()

    def finish_close(self):
        # Keep pumping Tk until the export writer has closed its snapshot.
        if any(thread.is_alive() for thread in self.exports):
            self.after(60, self.finish_close)
            return
        self.db.close()
        self.destroy()

    def report_callback_exception(self, exc, value, tb):
        if not self.exiting:
            if sys.stderr:
                super().report_callback_exception(exc, value, tb)
            messagebox.showerror(
                "Ghostie needs a little help",
                f"That action didn’t finish ({error_code(value)}). Check your local files and try again.",
                parent=self,
            )


def main():
    parser = argparse.ArgumentParser(description=TITLE)
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Use isolated sample pings without touching notification APIs",
    )
    args = parser.parse_args()
    try:
        instance = None if args.demo else Instance(DATA)
        try:
            if instance is not None and not instance.primary:
                return 0
            app = Ghostie(args.demo, instance=instance)
            app.mainloop()
        finally:
            if instance:
                instance.close()
    except (OSError, sqlite3.Error, tk.TclError) as exc:
        messagebox.showerror(
            "Ghostie couldn’t open",
            f"Check that the app assets and data folder are available.\n{DATA}\n{error_code(exc)}",
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
