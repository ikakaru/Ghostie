"""A second Start menu launch restores the existing companion from the tray."""

import ctypes
from ctypes import wintypes as w
from hashlib import sha256
import os
from pathlib import Path


class Instance:
    """An auto-reset event, scoped to this Windows session and data directory."""

    def __init__(self, data: Path):
        self.api = api = ctypes.WinDLL("kernel32", use_last_error=True)
        api.CreateEventW.argtypes = (w.LPVOID, w.BOOL, w.BOOL, w.LPCWSTR)
        api.CreateEventW.restype = w.HANDLE
        api.SetEvent.argtypes = (w.HANDLE,)
        api.WaitForSingleObject.argtypes = (w.HANDLE, w.DWORD)
        api.CloseHandle.argtypes = (w.HANDLE,)
        directory = os.path.normcase(str(data.resolve()))
        key = sha256(directory.encode("utf-8")).hexdigest()[:24]
        ctypes.set_last_error(0)
        self.handle = api.CreateEventW(None, False, False, "Local\\Ghostie.Open." + key)
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())
        self.primary = ctypes.get_last_error() != 183  # ERROR_ALREADY_EXISTS
        if not self.primary:
            api.SetEvent(self.handle)

    def requested(self):
        return self.api.WaitForSingleObject(self.handle, 0) == 0

    def close(self):
        if self.handle:
            self.api.CloseHandle(self.handle)
            self.handle = None
