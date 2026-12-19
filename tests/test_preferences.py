"""Settings persistence tests use only temporary directories."""

from dataclasses import replace
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from settings import Preferences
from themes import THEMES


class PreferenceTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.file = root / "data" / "settings.json"

    def test_first_launch_and_missing_keys(self):
        self.assertEqual(Preferences.load(self.file), Preferences())
        self.assertEqual(json.loads(self.file.read_text(encoding="utf-8"))["name"], "Karu")
        self.file.write_text('{"auto_monitor":false,"unknown":"ignore me"}', encoding="utf-8")
        self.assertEqual(Preferences.load(self.file), Preferences(auto_monitor=False))

    def test_round_trip_all_themes_and_fields(self):
        self.assertEqual(
            set(THEMES), {"Strawberry Milk", "Lavender Dream", "Matcha Cloud", "Midnight Ghost"}
        )
        for theme in THEMES:
            with self.subTest(theme=theme):
                prefs = Preferences(
                    name="かる ♡",
                    aliases="Kai,@Tea",
                    source="Discord PTB",
                    mode="Direct only",
                    groups=True,
                    auto_monitor=False,
                    startup=True,
                    tray=False,
                    sound=True,
                    animations=False,
                    topmost=True,
                    retention="30 days",
                    theme=theme,
                )
                prefs.save(self.file)
                loaded = Preferences.load(self.file)
                self.assertEqual(loaded, prefs)
                self.assertEqual(loaded.tags, ("かる ♡", "Kai", "@Tea"))

    def test_reject_corruption_without_overwriting(self):
        self.file.parent.mkdir()
        for invalid in (
            b"{",
            b"[]",
            b"\xff",
            b'{"auto_monitor":1}',
            b'{"startup":"true"}',
            b'{"name":"  "}',
            b'{"mode":"Everything"}',
            b'{"source":"all"}',
            b'{"retention":"1 hour"}',
            b'{"theme":"unknown"}',
            json.dumps({"name": "x" * 33}).encode(),
            json.dumps({"aliases": "x" * 501}).encode(),
        ):
            with self.subTest(invalid=invalid):
                self.file.write_bytes(invalid)
                with self.assertRaises(ValueError):
                    Preferences.load(self.file)
                self.assertEqual(self.file.read_bytes(), invalid)

    def test_failed_replace_preserves_old_file_and_discards_temp(self):
        before = Preferences(auto_monitor=False)
        before.save(self.file)
        with patch.object(Path, "replace", side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                replace(before, name="Another").save(self.file)
        self.assertEqual(Preferences.load(self.file), before)
        self.assertEqual(list(self.file.parent.iterdir()), [self.file])
