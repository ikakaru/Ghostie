"""Opt-in Windows smoke tests. Run in a fresh process with GHOSTIE_UI_TESTS=1.

Use real Tk widgets but no external dialogs, clipboard, tray, startup or listener.
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import gc
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
import weakref
from unittest.mock import Mock, patch

RUN_UI = sys.platform == "win32" and os.getenv("GHOSTIE_UI_TESTS") == "1"
if RUN_UI:
    import main


def buttons(parent):
    for widget in parent.winfo_children():
        if isinstance(widget, main.ctk.CTkButton):
            yield widget
        else:
            yield from buttons(widget)


@unittest.skipUnless(RUN_UI, "opt-in Windows Tk tests, set GHOSTIE_UI_TESTS=1")
class GhostieTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # A single interpreter owns the Tk image cache for the entire process.
        cls.root = Path(cls.enterClassContext(tempfile.TemporaryDirectory()))
        cls.app = main.Ghostie(demo=True, data=cls.root, use_tray=False)
        cls.addClassCleanup(cls.app.quit_app)
        cls.app.attributes("-alpha", 0)

    def setUp(self):
        app = self.app
        self.data = self.root / self._testMethodName
        app.data = self.data
        app.report_callback_exception = Mock()
        self.enterContext(patch("main.EXPORTS", self.data / "exports"))
        self.access = self.enterContext(patch("main.access_status", return_value="UNSPECIFIED"))
        self.request = self.enterContext(patch("main.request_access"))
        self.monitor = self.enterContext(patch("main.Monitor"))
        self.get_startup = self.enterContext(
            patch(
                "settings.get_startup",
                side_effect=lambda root, done: root.after(1, done, False, None),
            )
        )
        self.set_startup = self.enterContext(patch("settings.set_startup"))
        self.save_as = self.enterContext(patch("main.filedialog.asksaveasfilename"))
        self.enterContext(patch("winsound.PlaySound"))
        self.clear_clip = self.enterContext(patch.object(app, "clipboard_clear"))
        self.copy = self.enterContext(patch.object(app, "clipboard_append"))
        for name in ("showerror", "showinfo", "showwarning", "askyesno", "askokcancel"):
            setattr(
                self,
                name,
                self.enterContext(patch("tkinter.messagebox." + name, return_value=False)),
            )

    def tearDown(self):
        self.app.invalidate()
        self.app.report_callback_exception.assert_not_called()
        self.showerror.assert_not_called()

    def pump(self, done=lambda: True):
        # Worker-side GC can finalize Tk font objects. Only mainloop dispatches
        # Tk's cross-thread requests. A series of update() calls would time out.
        self.app.update()
        if done():
            return
        deadline = time.monotonic() + 5

        def tick():
            if done() or time.monotonic() > deadline:
                self.app.quit()
            else:
                self.app.after(10, tick)

        self.app.after(10, tick)
        self.app.mainloop()
        self.app.update_idletasks()
        self.assertTrue(done(), f"Timed out waiting for Tk, state {self.app.status}")

    def open(self, demo=True):
        app = self.app
        app.invalidate()
        app.db.close()
        app.deiconify()
        app.geometry("300x340")
        app.load_mode(demo)
        self.pump()
        return app.view

    def click(self, parent, command):
        key = "text" if isinstance(command, str) else "command"
        selected = [b for b in buttons(parent) if b.cget(key) == command]
        self.assertEqual(len(selected), 1, command)
        selected[0].invoke()
        self.pump()

    def test_demo_actions_and_layout(self):
        app = self.app
        view = self.open()
        self.assertIn("Demo", app.title())
        self.assertEqual(view.total, len(main.SAMPLES))
        self.assertTrue(app.overrideredirect())
        self.assertTrue(app.geometry().startswith("300x340"))
        self.assertGreater(view.scroll.canvas.winfo_height(), 100)
        for b in (view.toggle, view.add_btn, view.star, *[t[0] for t in view.tiles.values()]):
            self.assertTrue(b.winfo_ismapped())
        view.toggle.invoke()
        view.add_btn.invoke()
        self.assertFalse(app.active)
        self.assertEqual(view.total, len(main.SAMPLES))
        view.toggle.invoke()
        view.add_btn.invoke()
        self.assertEqual(view.total, len(main.SAMPLES) + 1)
        self.assertEqual(app.state_name(), "ping")
        record = next(iter(view.cards))
        before = app.db.stats()[2]
        self.pump(view.cards[record].winfo_ismapped)
        view.cards[record]._canvas.event_generate("<Button-1>", x=4, y=5)
        self.pump()
        first = view.detail
        self.assertTrue(first.record.is_read)
        self.assertEqual(app.db.stats()[2], before - 1)
        self.assertEqual(int(view.numbers[2].cget("text")), before - 1)
        self.click(first, first.copy)
        self.clear_clip.assert_called_once()
        self.copy.assert_called_once_with(record.content)
        self.click(first, first.favorite)
        self.click(first, first.read)
        self.assertFalse(first.record.is_read)
        self.click(first, first.read)
        view.close_detail()
        view.star.invoke()
        self.assertTrue(all(r.favorite for r in view.cards))
        view.filter("Unread")
        self.assertNotIn(record.id, [r.id for r in view.cards])
        view.tiles["Today"][0]._canvas.event_generate("<Button-1>", x=4, y=5)
        self.pump()
        self.assertEqual(view.tab, "Today")
        self.assertEqual(len(view.cards), app.db.stats()[1])
        view.filter("All Pings")
        view.entry.insert(0, "Yuki")
        view.queue_search(None)
        self.pump(lambda: app.search == "Yuki")
        self.assertEqual([r.sender for r in view.cards], ["Yuki"])
        view.open_detail(next(iter(view.cards)))
        card = view.detail
        self.click(card, card.delete)
        self.assertTrue(view.cards)
        self.askyesno.return_value = True
        self.click(card, card.delete)
        self.assertFalse(view.cards)
        view.reset_btn.invoke()
        self.assertEqual(len(view.cards), len(main.SAMPLES))
        self.access.assert_not_called()
        self.monitor.assert_not_called()
        self.assertFalse((self.data / "mentions.db").exists())

    def test_mark_all_read(self):
        view = self.open()
        db = self.app.db
        for i in range(20):
            db.insert(main.example(500 + i, "Test", i))
        before = db.stats()
        self.assertGreater(before[2], 15)
        view.filter("Unread")
        view.entry.insert(0, "Mika")
        view.do_search()
        view.read_all.invoke()
        self.assertEqual(db.stats(), (*before[:2], 0))
        self.assertFalse(view.cards)
        self.assertEqual((view.tab, view.entry.get()), ("Unread", "Mika"))
        self.assertEqual(view.read_all.cget("state"), "disabled")
        view.reset()
        view.add_btn.invoke()
        self.assertEqual(db.stats()[2], 1)
        self.assertEqual(view.read_all.cget("state"), "normal")

    def test_corner_layer(self):
        import ctypes as c
        from ctypes import wintypes as w
        from window_edge import corners, user

        self.open()
        self.pump()
        edge = self.app.edge
        self.assertTrue(edge.ready)
        self.assertTrue(user.IsWindowVisible(edge.edge))
        self.assertTrue(any(0 < a < 255 for a in corners(300, 340, 42, "#262133")[3::4]))
        self.app.geometry("+112+130")
        self.pump()
        bounds = []
        for handle in (edge.owner, edge.edge):
            rect = w.RECT()
            self.assertTrue(user.GetWindowRect(handle, c.byref(rect)))
            bounds.append(bytes(rect))
        self.assertEqual(*bounds)
        edge.hide()
        self.assertFalse(user.IsWindowVisible(edge.edge))
        # These points are inside the expanded corners but outside the old
        # circular clip. They must stay visible without the smoothing layer.
        from window_edge import gdi

        region = w.HANDLE(gdi.CreateRectRgn(0, 0, 0, 0))
        try:
            self.assertTrue(user.GetWindowRgn(edge.owner, region))
            width, height, _ = edge.key
            x, y = round(width * 0.08), round(height * 0.009)
            for px in (x, width - 1 - x):
                for py in (y, height - 1 - y):
                    self.assertTrue(gdi.PtInRegion(region, px, py))
            self.assertFalse(gdi.PtInRegion(region, 0, 0))
        finally:
            gdi.DeleteObject(region)
        self.app.restore()
        self.pump()
        self.assertTrue(user.IsWindowVisible(edge.edge))
        self.app.attributes("-alpha", 1.0)
        self.pump()
        self.assertEqual(user.GetWindowLongW(edge.owner, -20) & 0x40080, 0x80)

    def test_drag_pin_and_restore(self):
        app = self.app
        view = self.open()
        view.pin.invoke()
        self.pump()
        self.assertTrue(app.attributes("-topmost"))
        face = view.ghost.face._label
        face.event_generate("<Button-1>", x=6, y=6)
        face.event_generate("<B1-Motion>", x=-45, y=55)
        self.pump()
        face.event_generate("<ButtonRelease-1>", x=6, y=6)
        self.pump()
        saved = main.Preferences.load(app.pref_path)
        self.assertTrue(saved.topmost)
        self.assertEqual((saved.left, saved.top), (app.winfo_x(), app.winfo_y()))
        app.geometry("+1+1")
        self.pump()
        app.place_widget()
        self.pump()
        self.assertEqual((saved.left, saved.top), (app.winfo_x(), app.winfo_y()))
        view.pin.invoke()
        self.pump()
        self.assertFalse(app.prefs.topmost)

    def test_scroll_detail_navigation(self):
        from dataclasses import replace

        app = self.app
        view = self.open()
        for i in range(24):
            app.db.insert(replace(main.example(100 + i, "Test"), content="sample text " * 150))
        view.entry.insert(0, "sample text")
        view.do_search()
        view.filter("Today")
        self.pump()
        view.scroll.canvas.yview_moveto(1)
        self.pump(lambda: len(view.cards) == 24)
        view.scroll.canvas.yview_moveto(0.4)
        self.pump()
        old_y = view.scroll.canvas.canvasy(0)
        record = list(view.cards)[10]
        view.open_detail(record)
        self.pump()
        self.assertGreater(
            view.detail.scroll.body.winfo_height(), view.detail.scroll.canvas.winfo_height()
        )
        view.detail.scroll.canvas.yview_moveto(1)
        self.pump()
        view.close_detail()
        self.pump()
        self.assertAlmostEqual(view.scroll.canvas.canvasy(0), old_y, delta=1)
        self.assertEqual(view.entry.get(), "sample text")
        self.assertEqual(view.tab, "Today")
        self.assertTrue(app.geometry().startswith("300x340"))

    def test_removed_cards_are_released(self):
        view = self.open()
        ref = weakref.ref(next(iter(view.cards.values())))
        self.app.db.clear()
        view.refresh()
        self.pump()
        gc.collect()
        self.assertIsNone(ref())

    def test_settings_themes_isolation_and_export(self):
        app = self.app
        self.open()
        for theme, palette in main.THEMES.items():
            self.click(app.view, app.settings)
            form = app.view
            self.assertEqual(form.launch.cget("state"), "disabled")
            form.inputs["name"].set("Hana")
            form.inputs["theme"].set(theme)
            form.inputs["animations"].set(False)
            form.save_btn.invoke()
            self.pump()
            self.assertEqual(main.Preferences.load(app.pref_path), app.prefs)
            self.assertEqual(app.p.card, palette.card)
            self.assertEqual(app.prefs.theme, theme)
            self.assertFalse(app.view.ghost.animated)
        self.get_startup.assert_not_called()
        self.set_startup.assert_not_called()
        self.assertFalse((self.data / "settings.json").exists())
        app.settings()
        path = self.data / "export.json"
        self.save_as.return_value = str(path)
        self.click(app.view, "Export JSON")
        self.pump(lambda: not app.exports)
        self.assertEqual(len(json.loads(path.read_text(encoding="utf-8"))), len(main.SAMPLES))
        self.click(app.view, "Clear all pings…")
        self.assertGreater(app.db.stats()[0], 0)
        self.askyesno.return_value = True
        self.click(app.view, "Clear all pings…")
        self.assertEqual(app.db.stats(), (0, 0, 0))
        main.Preferences(auto_monitor=False).save(self.data / "settings.json")
        self.askokcancel.return_value = True
        self.click(app.view, app.switch_demo)
        self.assertFalse(app.demo)
        self.assertEqual(app.prefs.name, "Karu")
        self.assertEqual(app.db.stats(), (0, 0, 0))
        self.click(app.view, "Try demo mode")
        self.assertEqual(app.prefs.name, "Hana")
        self.assertEqual(app.db.stats()[0], len(main.SAMPLES))
        self.access.assert_not_called()

    def test_mock_consent_retry_capture_and_stale_callbacks(self):
        app = self.app
        view = self.open(demo=False)
        self.pump(lambda: self.request.called)
        self.request.call_args.args[1]("DENIED", "")
        self.pump(view.status.winfo_ismapped)
        self.assertTrue("access help" in view.status.cget("text"))
        self.assertEqual(view.toggle.cget("state"), "normal")
        self.monitor.assert_not_called()
        view.toggle.invoke()
        self.pump(lambda: self.request.call_count == 2)
        self.request.call_args.args[1]("ALLOWED", "")
        self.monitor.return_value.start.assert_called_once()
        accept, capture, status = self.monitor.call_args.args
        self.assertTrue(accept("Discord", ""))
        self.assertFalse(accept("Browser", ""))
        status("RUNNING", "Polling")
        self.pump(lambda: app.active and "access help" not in view.status.cget("text"))
        self.assertFalse("access help" in view.status.cget("text"))
        toast = main.Toast("Discord", "", 1, datetime.now(timezone.utc), "Mika", "@Karu hi!")
        with ThreadPoolExecutor(max_workers=1) as worker:
            worker.submit(capture, toast).result()
            worker.submit(capture, toast).result()
        self.pump(lambda: view.total == 1)
        view.toggle.invoke()
        self.monitor.return_value.stop.assert_called_once()
        status("RUNNING", "Events")
        capture(main.Toast("Discord", "", 2, toast.created, "Mika", "@Karu again"))
        self.pump(lambda: app.events.empty())
        self.assertFalse(app.active)
        self.assertEqual(app.db.stats()[0], 1)

    def test_bad_settings_fail_closed_and_startup_error(self):
        self.data.mkdir()
        path = self.data / "settings.json"
        path.write_bytes(b"{")
        app = self.app
        self.open(demo=False)
        self.pump(lambda: self.showwarning.called)
        self.assertFalse(app.active)
        self.access.assert_not_called()
        app.settings()
        form = app.view
        self.pump(lambda: form.startup_before is not None)
        form.inputs["startup"].set(True)
        form.save_btn.invoke()
        self.set_startup.call_args.args[2](False, "Startup disabled by policy")
        self.assertFalse(form.inputs["startup"].get())
        self.assertEqual(path.read_bytes(), b"{")
        form.save_btn.invoke()
        self.assertFalse(main.Preferences.load(path).auto_monitor)
        self.access.side_effect = OSError()
        app.view.toggle.invoke()
        self.pump(lambda: app.status == "ERROR" and "access help" in app.view.status.cget("text"))
        self.assertTrue("access help" in app.view.status.cget("text"))
        self.monitor.assert_not_called()
