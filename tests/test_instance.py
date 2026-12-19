"""A local event should bring an existing window forward once per launch."""

import sys
import tempfile
from pathlib import Path
import unittest
from instance import Instance


@unittest.skipUnless(sys.platform == "win32", "Windows session event")
class InstanceTests(unittest.TestCase):
    def test_launch_and_restore(self):
        with tempfile.TemporaryDirectory() as tmp:

            def start(folder):
                obj = Instance(Path(tmp) / folder)
                self.addCleanup(obj.close)
                return obj

            first = start("main")
            other = start("other")
            self.assertTrue(first.primary)
            self.assertTrue(other.primary)
            self.assertFalse(first.requested())
            self.assertFalse(start("main").primary)
            self.assertTrue(first.requested())
            self.assertFalse(first.requested())
            self.assertFalse(other.requested())
