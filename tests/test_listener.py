"""Exercise the listener using fake WinRT projections, with no notification access."""

import asyncio
from collections import deque
from datetime import datetime, timedelta, timezone
import sys
from types import SimpleNamespace as Object
import unittest
from unittest.mock import AsyncMock, Mock, call, patch

import notification_listener as listener


START = datetime(2026, 4, 6, 12, tzinfo=timezone.utc)
ALLOWED = Object(name="ALLOWED")
DENIED = Object(name="DENIED")
APP_ID = "com.squirrel.Discord.Discord"


def item(*lines, created=START, name="Discord", uid=14):
    elements = [Object(text=text) for text in lines]
    binding = Object(get_text_elements=lambda: elements)
    return Object(
        id=uid,
        creation_time=created,
        app_info=Object(display_info=Object(display_name=name), app_user_model_id=APP_ID),
        notification=Object(visual=Object(get_binding=Mock(return_value=binding))),
    )


class ConsentTests(unittest.TestCase):
    def setUp(self):
        self.pending = deque()
        self.root = Object(after=lambda delay, fn: self.pending.append(fn))
        self.done = Mock()
        module = Object(AsyncStatus=Object(STARTED=0))
        self.enterContext(patch.dict(sys.modules, {"winrt.windows.foundation": module}))
        self.native = self.enterContext(patch.object(listener, "_listener"))
        self.operation = self.native.return_value.request_access_async.return_value

    def test_consent_yields_to_ui_and_returns_exact_status_once(self):
        for state in (ALLOWED, DENIED, Object(name="UNSPECIFIED")):
            with self.subTest(state=state.name):
                self.done.reset_mock()
                self.operation.reset_mock()
                self.operation.status = 0
                self.operation.get_results.return_value = state
                listener.request_access(self.root, self.done)
                self.pending.popleft()()
                self.done.assert_not_called()
                self.operation.get_results.assert_not_called()
                self.operation.status = 1
                self.pending.popleft()()
                self.done.assert_called_once_with(state.name, "")
                self.assertFalse(self.pending)

    def test_failed_operation_reports_only_error_code(self):
        error = OSError("sensitive notification detail")
        error.winerror = -2147024891
        self.operation.status = 3
        self.operation.get_results.side_effect = error
        listener.request_access(self.root, self.done)
        self.pending.popleft()()
        self.done.assert_called_once_with("ERROR", "Windows 0x80070005")

    def test_unavailable_projection(self):
        self.native.side_effect = ImportError("winrt")
        listener.request_access(self.root, self.done)
        self.done.assert_called_once_with("ERROR", "WinRT dependency missing")
        self.assertFalse(self.pending)

    def test_rejects_request_off_ui_thread(self):
        with patch.object(listener, "threading", Mock()):
            with self.assertRaises(RuntimeError):
                listener.request_access(self.root, self.done)
        self.native.assert_not_called()


class ExtractionTests(unittest.TestCase):
    def test_reads_title_and_body_and_normalizes_naive_timestamp(self):
        toast = item("  Rin ", " @Karu ", "Hi! ", created=START.replace(tzinfo=None))
        accept = Mock(return_value=True)
        result = listener.extract(toast, accept, "ToastGeneric", START)
        accept.assert_called_once_with("Discord", APP_ID)
        toast.notification.visual.get_binding.assert_called_once_with("ToastGeneric")
        self.assertEqual(result, listener.Toast("Discord", APP_ID, 14, START, "Rin", "@Karu\nHi!"))

    def test_private_and_pre_session_text_is_never_read(self):
        old = (START - timedelta(microseconds=1)).astimezone(timezone(timedelta(hours=8)))
        private = item("private", name="Other app")
        private.app_info.app_user_model_id = "Other app"
        stale = item("prior session", created=old)
        accept = Mock(side_effect=lambda name, _: name == "Discord")
        for toast in (private, stale):
            self.assertIsNone(listener.extract(toast, accept, "ToastGeneric", START))
            toast.notification.visual.get_binding.assert_not_called()
        accept.assert_called_once_with("Other app", "Other app")

    def test_missing_name_and_title_stay_empty(self):
        toast = item(None, "visible text")
        del toast.app_info.display_info
        result = listener.extract(toast, lambda _, app: app == APP_ID, "ToastGeneric", START)
        self.assertEqual((result.source, result.title, result.body), ("", "", "visible text"))

    def test_empty_or_unavailable_content_is_skipped(self):
        toast = item(" ", None)
        accept = Mock(return_value=True)
        self.assertIsNone(listener.extract(toast, accept, "ToastGeneric", START))
        toast.notification.visual.get_binding.return_value = None
        self.assertIsNone(listener.extract(toast, accept, "ToastGeneric", START))


class MonitoringTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        fake = Object(
            NotificationKinds=Object(TOAST=1),
            KnownNotificationBindings=Object(toast_generic="ToastGeneric"),
        )
        self.enterContext(patch.dict(sys.modules, {"winrt.windows.ui.notifications": fake}))
        self.native = Mock()
        self.native.get_access_status.return_value = ALLOWED
        self.native.get_notifications_async = AsyncMock(return_value=[])
        self.native.add_notification_changed.return_value = 0  # A valid, falsy event token.
        self.status, self.capture = Mock(), Mock()
        self.worker = listener.Monitor(
            lambda name, _: name == "Discord", self.capture, self.status, since=START
        )

    async def run_worker(self):
        # Make a missed wake-up fail quickly instead of waiting out the polling interval.
        await asyncio.wait_for(self.worker.listen(self.native), timeout=1.0)

    async def test_denied_never_subscribes_or_enumerates(self):
        self.native.get_access_status.return_value = DENIED
        await self.run_worker()
        self.status.assert_called_once_with("DENIED", "")
        self.native.add_notification_changed.assert_not_called()
        self.native.get_notifications_async.assert_not_awaited()

    async def test_unspecified_permission_stays_distinct_from_denial(self):
        self.native.get_access_status.return_value = Object(name="UNSPECIFIED")
        await self.run_worker()
        self.status.assert_called_once_with("UNSPECIFIED", "")
        self.native.get_notifications_async.assert_not_awaited()

    async def test_pause_discards_in_flight_notifications(self):
        async def pause(_):
            self.worker.stop()
            return [item("Rin", "@Karu")]

        self.native.get_notifications_async.side_effect = pause
        await self.run_worker()
        self.capture.assert_not_called()
        self.status.assert_not_called()
        self.native.remove_notification_changed.assert_called_once_with(0)

    async def test_revoke_during_enumeration_discards_pending_results(self):
        toast = item("Rin", "@Karu")

        async def revoke(_):
            self.native.get_access_status.return_value = DENIED
            return [toast]

        self.native.get_notifications_async.side_effect = revoke
        await self.run_worker()
        self.capture.assert_not_called()
        toast.notification.visual.get_binding.assert_not_called()
        self.status.assert_called_once_with("DENIED", "")
        self.native.remove_notification_changed.assert_called_once_with(0)

    async def test_short_lived_direct_ping_before_snapshot(self):
        for header in ("Mika (#chat, Club)", "Mika (#Voice Lounge, Club)"):
            self.native.get_notification.return_value = item(header, "@Karu hi")
            def subscribe(handler):
                handler(None, Object(change_kind=Object(name="ADDED"), user_notification_id=14))
                return 1
            self.native.add_notification_changed.side_effect = subscribe
            worker = listener.Monitor(lambda name, _: name == "Discord", self.capture,
                                      self.status, since=START)
            self.capture.side_effect = lambda toast: worker.stop()
            await asyncio.wait_for(worker.listen(self.native), timeout=1)
            self.assertEqual(self.capture.call_args.args[0].title, header)
            self.native.get_notifications_async.assert_not_awaited()

    async def test_change_event_wakes_worker_and_stop_unsubscribes(self):
        async def snapshots(_):
            if self.native.get_notifications_async.await_count == 1:
                handler = self.native.add_notification_changed.call_args.args[0]
                handler(self.native, Object())
                return []
            return [item("Rin", "new message")]

        self.native.get_notifications_async.side_effect = snapshots
        self.capture.side_effect = lambda toast: self.worker.stop()
        await self.run_worker()
        self.status.assert_called_once_with("RUNNING", "Events")
        self.assertEqual(self.native.get_notifications_async.await_args_list, [call(1), call(1)])
        self.capture.assert_called_once()
        self.native.remove_notification_changed.assert_called_once_with(0)

    async def test_polling_skips_bad_items_and_unchanged_notifications(self):
        self.native.add_notification_changed.side_effect = OSError("events unavailable")
        broken = item("removed", uid=15)
        broken.notification.visual.get_binding.side_effect = OSError("gone")
        first = item("Rin", "first")
        second = item("Rin", "second", created=START + timedelta(seconds=1))
        self.native.get_notifications_async.side_effect = [[broken, first, first], [first, second]]

        async def timeout(waiter, delay):
            waiter.close()
            if self.native.get_notifications_async.await_count == 2:
                self.native.get_access_status.return_value = DENIED
            raise TimeoutError

        # Inject a deterministic clock only in this module. Keep asyncio's test loop intact.
        clock = Object(
            get_running_loop=asyncio.get_running_loop, Event=asyncio.Event, wait_for=timeout
        )
        with patch.object(listener, "asyncio", clock):
            await self.run_worker()
        self.assertEqual([c.args[0].body for c in self.capture.call_args_list], ["first", "second"])
        first.notification.visual.get_binding.assert_called_once()
        self.assertEqual(
            self.status.call_args_list, [call("RUNNING", "Polling"), call("DENIED", "")]
        )
        self.native.remove_notification_changed.assert_not_called()
