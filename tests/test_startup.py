"""Exercise sign-in behavior against fakes. Never write real startup settings."""

from pathlib import Path
from types import SimpleNamespace
import sys
import unittest
from unittest.mock import MagicMock, Mock, patch

import startup


class StartupTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(startup.sys, "platform", "win32"))
        self.enterContext(patch.object(startup, "PACKAGE_FAMILY", None))
        self.registry = MagicMock(REG_SZ=1)
        self.enterContext(patch.dict(sys.modules, {"winreg": self.registry}))
        self.queue = []

    def after(self, delay, call, *args):
        self.queue.append((call, args))

    def run_request(self, request=None):
        done = Mock()
        if request is None:
            startup.get_startup(self, done)
        else:
            startup.set_startup(self, request, done)
        done.assert_not_called()
        while self.queue:
            call, args = self.queue.pop(0)
            call(*args)
        done.assert_called_once()
        return done.call_args.args

    def test_absent_is_read_only(self):
        self.registry.QueryValueEx.side_effect = FileNotFoundError
        self.assertEqual(self.run_request(), (False, None))
        self.assertEqual(self.run_request(False), (False, None))
        self.registry.CreateKeyEx.assert_not_called()
        self.registry.DeleteValue.assert_not_called()

    def test_frozen_round_trip(self):
        self.enterContext(patch.object(sys, "frozen", True, create=True))
        self.enterContext(patch.object(sys, "executable", r"C:\My Apps\Ghostie.exe"))
        command = r'"C:\My Apps\Ghostie.exe"'
        entry = (command, 1)
        self.registry.QueryValueEx.side_effect = [
            FileNotFoundError,
            entry,
            entry,
            FileNotFoundError,
        ]
        self.assertEqual(self.run_request(True), (True, None))
        self.assertEqual(
            self.registry.SetValueEx.call_args.args[1:], (startup.VALUE_NAME, 0, 1, command)
        )
        self.assertEqual(self.run_request(False), (False, None))
        self.registry.DeleteValue.assert_called_once()

    def test_source_uses_pythonw_and_quotes_both_paths(self):
        self.enterContext(patch.object(sys, "executable", "My Python/python.exe"))
        self.enterContext(patch.object(startup, "ROOT", Path("My Ghostie")))
        interpreter = Path("My Python/pythonw.exe")
        script = Path("My Ghostie/main.py")
        self.assertEqual(startup._command(), f'"{interpreter}" "{script}"')

    def test_different_startup_command_is_untouched(self):
        self.registry.QueryValueEx.return_value = ("Other program", 1)
        for request in (True, False):
            enabled, error = self.run_request(request)
            self.assertFalse(enabled)
            self.assertTrue(error)
        self.registry.DeleteValue.assert_not_called()
        self.registry.SetValueEx.assert_not_called()

    def test_registry_access_denial_reports_previous_state(self):
        self.registry.QueryValueEx.return_value = (startup._command(), 1)
        self.registry.DeleteValue.side_effect = PermissionError
        enabled, error = self.run_request(False)
        self.assertTrue(enabled)
        self.assertTrue(error)

    def test_packaged_task_respects_os_and_policy(self):
        states = SimpleNamespace(
            DISABLED=0, DISABLED_BY_USER=1, ENABLED=2, DISABLED_BY_POLICY=3, ENABLED_BY_POLICY=4
        )
        task = Mock(state=states.DISABLED)
        task.disable.side_effect = lambda: setattr(task, "state", states.DISABLED)
        task.request_enable_async.return_value = SimpleNamespace(
            status=1, get_results=lambda: states.ENABLED
        )
        api = Mock()
        api.get_async.return_value = SimpleNamespace(status=1, get_results=lambda: task)
        modules = {
            "winrt.windows.applicationmodel": SimpleNamespace(
                StartupTask=api, StartupTaskState=states
            ),
            "winrt.windows.foundation": SimpleNamespace(AsyncStatus=SimpleNamespace(STARTED=0)),
        }
        self.enterContext(patch.dict(sys.modules, modules))
        self.enterContext(patch.object(startup, "PACKAGE_FAMILY", "Ghostie.LittleGhost_example"))
        self.assertEqual(self.run_request(), (False, None))
        task.request_enable_async.assert_not_called()
        self.assertEqual(self.run_request(True), (True, None))
        task.state = states.ENABLED
        self.assertEqual(self.run_request(False), (False, None))
        task.state = states.DISABLED_BY_USER
        self.assertIn("Settings", self.run_request(True)[1])
        task.state = states.ENABLED_BY_POLICY
        self.assertIn("policy", self.run_request(False)[1])
        task.request_enable_async.assert_called_once()
        task.disable.assert_called_once()
        operation = Mock(status=0)
        api.get_async.return_value = operation
        with patch.object(startup, "monotonic", side_effect=[0, 1, 20]):
            self.assertIn("timed out", self.run_request(True)[1])
        operation.cancel.assert_called_once()
        self.registry.SetValueEx.assert_not_called()
