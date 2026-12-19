"""Opt-in Windows sign-in launch. Only set_startup may change registration."""

from collections.abc import Callable
from pathlib import Path
import sys
from time import monotonic

from config import PACKAGE_FAMILY, ROOT

Callback = Callable[[bool, str | None], None]
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "Ghostie.LittleGhost"
TASK_ID = "GhostieStartup"


def _command() -> str:
    # Windows file names cannot contain double quotes. Always quote each path.
    executable = Path(sys.executable)
    if getattr(sys, "frozen", False):
        return f'"{executable}"'
    pythonw = executable.with_name("pythonw.exe")
    script = ROOT / "main.py"
    return f'"{pythonw}" "{script}"'


def _registry(request: bool | None) -> tuple[bool, str | None]:
    import winreg

    command = _command()

    def read():
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
                return winreg.QueryValueEx(key, VALUE_NAME)
        except FileNotFoundError:
            return None

    active = False
    try:
        entry = read()
        if entry and entry != (command, winreg.REG_SZ):
            return False, "A different copy owns Ghostie’s startup entry. Disable it there first."
        active = entry is not None
        if request is None or request == active:
            return active, None
        if request:
            # The Run key accepts a command of at most 260 UTF-16 code units.
            if len(command.encode("utf-16-le")) > 260 * 2:
                return (
                    False,
                    "The startup path exceeds 260 characters. Move Ghostie to a shorter path.",
                )
            if not getattr(sys, "frozen", False):
                if not Path(sys.executable).with_name("pythonw.exe").is_file():
                    return (
                        False,
                        "Windows startup needs pythonw.exe beside your Python interpreter.",
                    )
            with winreg.CreateKeyEx(
                winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE
            ) as key:
                winreg.SetValueEx(key, VALUE_NAME, 0, winreg.REG_SZ, command)
        else:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
                winreg.DeleteValue(key, VALUE_NAME)
        active = read() == (command, winreg.REG_SZ)
        if active != request:
            return active, "Windows did not save the startup change."
    except OSError:
        return active, "Windows could not access your sign-in settings. Check Apps → Startup."
    return active, None


def _packaged(root, request: bool | None, done: Callback) -> None:
    # Poll WinRT on Tk's thread. No blocking .get() or cross-thread Tk calls.
    active = False
    deadline = monotonic() + 15

    def finish(state):
        enabled = state in (State.ENABLED, State.ENABLED_BY_POLICY)
        error = None
        if request is not None and enabled != request:
            if state == State.DISABLED_BY_USER:
                error = "Turn Ghostie on in Windows Settings → Apps → Startup."
            elif state in (State.ENABLED_BY_POLICY, State.DISABLED_BY_POLICY):
                error = "Windows policy controls startup for this app."
            else:
                error = "Windows did not save the startup change."
        done(enabled, error)

    def poll(operation, enabling=False):
        nonlocal active
        try:
            if operation.status == AsyncStatus.STARTED:
                if monotonic() < deadline:
                    root.after(40, poll, operation, enabling)
                    return
                operation.cancel()
                raise TimeoutError
            result = operation.get_results()
            if enabling:
                state = result
            else:
                state = result.state
                active = state in (State.ENABLED, State.ENABLED_BY_POLICY)
                if request is True and state == State.DISABLED:
                    root.after(0, poll, result.request_enable_async(), True)
                    return
                if request is False and state == State.ENABLED:
                    result.disable()
                    state = result.state
        except TimeoutError:
            done(active, "Windows startup check timed out. Check Apps → Startup.")
            return
        except (OSError, RuntimeError, AttributeError, ValueError):
            done(active, "Windows could not access Ghostie’s startup task. Check Apps → Startup.")
            return
        finish(state)

    try:
        from winrt.windows.applicationmodel import StartupTask, StartupTaskState as State
        from winrt.windows.foundation import AsyncStatus

        operation = StartupTask.get_async(TASK_ID)
    except (ImportError, OSError, RuntimeError, ValueError):
        done(False, "Ghostie’s startup task is unavailable. Check the installed package.")
        return
    poll(operation)


def _start(root, request: bool | None, callback: Callback) -> None:
    if sys.platform != "win32":
        callback(False, "Launch at sign-in requires Windows.")
    elif PACKAGE_FAMILY:
        _packaged(root, request, callback)
    else:
        callback(*_registry(request))


def get_startup(root, callback: Callback) -> None:
    """Report this copy's registration on the next UI turn without changing it."""
    root.after(0, _start, root, None, callback)


def set_startup(root, enabled: bool, callback: Callback) -> None:
    """Apply an explicit preference and report Windows' resulting state."""
    root.after(0, _start, root, enabled, callback)
