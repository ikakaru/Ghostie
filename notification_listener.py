"""Read-only Windows notification adapter. Importing it never requests access."""

from __future__ import annotations

import asyncio
import contextlib
import queue
import sys
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable


@dataclass(frozen=True, slots=True)
class Toast:
    source: str
    app_id: str
    notification_id: int
    created: datetime
    title: str
    body: str


def _listener():
    if sys.platform != "win32" or sys.getwindowsversion().build < 14393:
        raise RuntimeError("Requires Windows 10 build 14393 or later.")
    # Native projections import these namespaces lazily, also inside PyInstaller.
    import winrt.windows.applicationmodel  # noqa: F401
    import winrt.windows.foundation.collections  # noqa: F401
    from winrt.windows.ui.notifications.management import UserNotificationListener

    return UserNotificationListener.current


def access_status() -> str:
    return _listener().get_access_status().name


def request_access(root, done: Callable[[str, str], None]) -> None:
    """Begin on Tk's UI thread and let Tk pump Windows messages during consent."""
    if threading.current_thread() is not threading.main_thread():
        raise RuntimeError("Request access from the UI thread.")
    try:
        from winrt.windows.foundation import AsyncStatus

        operation = _listener().request_access_async()
    except Exception as exc:
        done("ERROR", error_code(exc))
        return

    def check():
        try:
            if operation.status == AsyncStatus.STARTED:
                root.after(100, check)
                return
            result = operation.get_results().name
        except Exception as exc:
            done("ERROR", error_code(exc))
            return
        done(result, "")

    root.after(20, check)


def error_code(exc: Exception) -> str:
    # Avoid writing notification contents or unrelated app names into errors.
    code = getattr(exc, "winerror", None)
    if code is not None:
        return f"Windows 0x{code & 0xFFFFFFFF:08X}"
    if isinstance(exc, ImportError):
        return "WinRT dependency missing"
    return type(exc).__name__


def extract(item, accept_source, binding_name: str, since: datetime) -> Toast | None:
    created = item.creation_time
    if created.tzinfo is None:
        created = created.replace(tzinfo=timezone.utc)
    if created < since:
        return None
    info = item.app_info
    name = app_id = ""
    with contextlib.suppress(AttributeError, OSError, RuntimeError):
        name = info.display_info.display_name or ""
    with contextlib.suppress(AttributeError, OSError, RuntimeError):
        app_id = info.app_user_model_id or ""
    if not accept_source(name, app_id):
        return None  # Never read the text of unrelated applications.
    binding = item.notification.visual.get_binding(binding_name)
    if binding is None:
        return None
    lines = [(element.text or "").strip() for element in binding.get_text_elements()]
    if not any(lines):
        return None
    return Toast(name, app_id, item.id, created, lines[0], "\n".join(lines[1:]).strip())


class Monitor:
    """One worker per monitoring session. Callbacks run off the Tk thread."""

    def __init__(self, accept_source, capture, status, *, since=None):
        self.accept_source, self.capture, self.status = accept_source, capture, status
        self.since = since or datetime.now(timezone.utc)
        self._stop = threading.Event()
        self._loop = None
        self._wake = None
        self.thread = threading.Thread(target=self._run, daemon=True, name="Ghostie listener")

    def start(self):
        self.thread.start()

    def stop(self):
        self._stop.set()
        self._signal()

    def _signal(self, *_):
        loop = self._loop
        if loop and self._wake:
            with contextlib.suppress(RuntimeError):
                loop.call_soon_threadsafe(self._wake.set)

    def _run(self):
        try:
            from winrt.runtime import init_apartment, uninit_apartment, ApartmentType

            init_apartment(ApartmentType.MULTI_THREADED)
            try:
                asyncio.run(self.listen(_listener()))
            finally:
                uninit_apartment()
        except Exception as exc:
            if not self._stop.is_set():
                self.status("ERROR", error_code(exc))

    async def listen(self, listener):
        from winrt.windows.ui.notifications import NotificationKinds, KnownNotificationBindings

        self._loop = asyncio.get_running_loop()
        self._wake = asyncio.Event()
        token = None
        seen = set()
        pending = queue.SimpleQueue()

        def changed(_, event):
            with contextlib.suppress(AttributeError, OSError, RuntimeError):
                if event.change_kind.name == "ADDED":
                    pending.put(event.user_notification_id)
            self._signal()

        try:
            initial = listener.get_access_status().name
            if initial != "ALLOWED":
                self.status(initial, "")
                return
            # Some desktop contexts can enumerate toasts but cannot register events.
            with contextlib.suppress(OSError, RuntimeError, NotImplementedError):
                token = listener.add_notification_changed(changed)
            first = True
            while not self._stop.is_set():
                self._wake.clear()
                access = listener.get_access_status().name
                if access != "ALLOWED":
                    self.status(access, "")
                    return
                # A preview can disappear before the full notification list arrives.
                # Read newly announced IDs first, on the authorized worker thread.
                while not pending.empty() and not self._stop.is_set():
                    uid = pending.get_nowait()
                    try:
                        item = listener.get_notification(uid)
                        if item is None or (item.id, item.creation_time) in seen:
                            continue
                        toast = extract(item, self.accept_source,
                                        KnownNotificationBindings.toast_generic, self.since)
                    except (OSError, AttributeError, ValueError, OverflowError, TypeError, RuntimeError):
                        continue  # Fall back to the regular snapshot.
                    if toast and not self._stop.is_set() and listener.get_access_status().name == "ALLOWED":
                        seen.add((toast.notification_id, toast.created))
                        self.capture(toast)
                if self._stop.is_set():
                    return
                items = await listener.get_notifications_async(NotificationKinds.TOAST)
                if self._stop.is_set():
                    return
                if listener.get_access_status().name != "ALLOWED":
                    self.status("DENIED", "")
                    return
                if first:
                    self.status("RUNNING", "Events" if token is not None else "Polling")
                    first = False
                current = set()
                for item in items:
                    if self._stop.is_set():
                        return
                    try:
                        key = (item.id, item.creation_time)
                        if key in seen or key in current:
                            current.add(key)
                            continue
                        toast = extract(
                            item,
                            self.accept_source,
                            KnownNotificationBindings.toast_generic,
                            self.since,
                        )
                        current.add(key)
                    except (
                        OSError,
                        AttributeError,
                        ValueError,
                        OverflowError,
                        TypeError,
                        RuntimeError,
                    ):
                        # A malformed / just-removed toast must not break the next one.
                        continue
                    if toast and not self._stop.is_set():
                        self.capture(toast)
                seen = current
                del items
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(self._wake.wait(), 5.0 if token is not None else 1.5)
        finally:
            if token is not None:
                with contextlib.suppress(OSError, RuntimeError):
                    listener.remove_notification_changed(token)
            self._loop = None


def probe():
    """Check only. No prompts, text access, database writes, or app-name output."""
    print("Access", access_status())
    if access_status() != "ALLOWED":
        return 1
    result = []
    ready = threading.Event()

    def report(state, detail):
        result.append(state)
        print("Listener", state, detail)
        ready.set()

    watcher = Monitor(lambda *_: False, lambda *_: None, report)
    watcher.start()
    ready.wait(12)
    watcher.stop()
    watcher.thread.join(2)
    return 0 if result == ["RUNNING"] else 1


if __name__ == "__main__":
    raise SystemExit(probe())
