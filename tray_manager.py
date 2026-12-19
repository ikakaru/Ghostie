"""Keep pystray on its own Windows message loop. Tk owns all UI state."""

from threading import Event, Thread

from PIL import Image

from config import ASSETS
from mascot import MESSAGES


class TrayManager:
    def __init__(self, post):
        self.post = post
        self.ready = Event()
        self.closed = Event()
        self.icon = None
        self.active = False
        self.worker = Thread(target=self._run, name="Ghostie tray", daemon=True)
        self.worker.start()

    def _run(self):
        try:
            import pystray

            def action(name):
                return lambda: self.post(name)

            menu = pystray.Menu(
                pystray.MenuItem("Open Ghostie", action("open"), default=True),
                pystray.MenuItem(lambda _: "Pause" if self.active else "Resume", action("toggle")),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("Quit Ghostie", action("quit")),
            )
            with Image.open(ASSETS / "icons/ghostie.png") as source:
                self.icon = pystray.Icon("Ghostie", source.copy(), "Ghostie", menu)
            self.icon.run(setup=self._setup)
        except Exception:
            pass
        finally:
            self.ready.clear()
            if not self.closed.is_set():
                self.post("failed")

    def _setup(self, icon):
        try:
            if self.closed.is_set():
                icon.stop()
                return
            icon.visible = True
            self.ready.set()
            self.post("ready")
        except Exception:
            self.post("failed")
            icon.stop()

    def update(self, active, state, demo=False):
        changed = active != self.active
        self.active = active
        if self.ready.is_set():
            try:
                self.icon.title = ("Ghostie (Demo) • " if demo else "Ghostie • ") + MESSAGES[state]
                if changed:
                    self.icon.update_menu()
            except Exception:
                self.ready.clear()
                self.post("failed")

    def stop(self):
        self.closed.set()
        if self.icon:
            self.icon.stop()
