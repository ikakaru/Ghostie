import csv
import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

from database import Database
from mention_detector import detect, is_discord
from notification_listener import Toast


def sample(**changes):
    toast = Toast(
        "Discord",
        "com.squirrel.Discord.Discord",
        1,
        datetime.now(timezone.utc),
        "Mika (#lounge, Cloud Club)",
        "@Karu meet at the café?",
    )
    return replace(toast, **changes)


class DetectorTests(unittest.TestCase):
    def test_discord_isolates_and_unicode(self):
        title = "\u2068みか👩🏽‍💻\u2069 (\u2068#絵-🎨\u2069, \u2068خانه‌ی من\u2069)"
        body = "\u200e@\u2068Karu\u2069 سلام می‌روم 👨‍👩‍👧‍👦 ❤️"
        result = detect(sample(title=title, body=body), ("Karu",), "Direct only")
        self.assertEqual((result.sender, result.channel, result.server),
                         ("みか👩🏽‍💻", "絵-🎨", "خانه‌ی من"))
        self.assertEqual(result.content, "@Karu سلام می‌روم 👨‍👩‍👧‍👦 ❤️")
        self.assertEqual(result.title, "みか👩🏽‍💻 (#絵-🎨, خانه‌ی من)")

    def test_duplicate_header_is_not_message_content(self):
        title = "Mika (#lounge, Cloud Club)"
        for body in ("", title, "\u2068"+title+"\u2069"):
            result = detect(sample(body=body), (), "All Discord")
            self.assertEqual(result.content, "")
            self.assertEqual(result.title, title)
        message = "@Karu ❤\n" + title + " is quoted here"
        self.assertEqual(detect(sample(body=title+"\r\n"+message), ("Karu",)).content, message)
        self.assertEqual(detect(sample(body=title+" hello"), (), "All Discord").content,
                         title+" hello")

    def test_exact_sources(self):
        self.assertTrue(is_discord("", "com.squirrel.Discord.Discord", "Discord"))
        self.assertTrue(is_discord("Discord PTB", ""))
        self.assertTrue(is_discord("DiscordCanary", "", "Discord Canary"))
        self.assertFalse(is_discord("Discord", "", "Discord Canary"))
        self.assertFalse(is_discord("Discordium", "com.squirrel.Discord.Discord.ad"))
        self.assertIsNone(detect(sample(source="Browser", app_id=""), (), "All Discord"))

    def test_direct_aliases_are_literal(self):
        for body in ("@KARU.", "hey, @karu!", "🍓 @かる", "@A+B", "@Karu Rose!"):
            with self.subTest(body=body):
                names = (" @karu ", "かる", "A+B", "Karu Rose")
                self.assertEqual(
                    detect(sample(body=body), names, "Direct only").classification, "Likely"
                )
        for body in ("@karun", "@karu.art", "email@karu.net", "@AAAB", "an @", "@everyone"):
            with self.subTest(body=body):
                self.assertIsNone(
                    detect(sample(body=body), ("karu", "", "A+B", "everyone"), "Direct only", True)
                )

    def test_modes(self):
        ordinary = sample(body="Bring snacks")
        self.assertIsNone(detect(ordinary))
        self.assertEqual(detect(ordinary, (), "All Discord").classification, "Possible")
        self.assertIsNone(detect(sample(body="", title=""), (), "All Discord"))
        for group in ("@HERE", "@everyone"):
            self.assertIsNone(detect(sample(body=group)))
            self.assertEqual(detect(sample(body=group), groups=True).classification, "Likely")
        for phrase in ("Mika mentioned you", "Mika mentions you"):
            toast = sample(title=phrase, body="hello")
            self.assertEqual(detect(toast).classification, "Likely")
            self.assertIsNone(detect(toast, (), "Direct only"))

    def test_parse_only_recognized_titles(self):
        for title in (
            "Mika (#lounge, Cloud Club)",
            "Mika in #lounge (Cloud Club)",
            "Mika mentioned you in #lounge (Cloud Club)",
        ):
            mention = detect(sample(title=title), ("Karu",))
            self.assertEqual(
                (mention.sender, mention.channel, mention.server), ("Mika", "lounge", "Cloud Club")
            )
            self.assertEqual(mention.title, title)
        unknown = detect(sample(title="@Karu come see!", body=""), ("Karu",))
        self.assertEqual(unknown.content, "@Karu come see!")
        self.assertEqual((unknown.sender, unknown.channel, unknown.server), (None, None, None))


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "data" / "mentions.db"
        self.db = Database(self.path)
        self.addCleanup(lambda: self.db.close())
        self.mention = detect(sample(), ("Karu",))

    def test_persistence_and_duplicate_identity(self):
        self.assertTrue(self.db.insert(self.mention))
        self.db.close()
        self.db = Database(self.path)
        self.assertFalse(self.db.insert(replace(self.mention, content="Changed preview")))
        self.assertEqual(self.db.list()[0].content, self.mention.content)
        fresh = sample(notification_id=1, created=self.mention.created + timedelta(seconds=1))
        self.assertTrue(self.db.insert(detect(fresh, ("Karu",))))
        self.assertEqual(self.db.list()[0].created, fresh.created)

    def test_concurrent_inserts(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(self.db.insert, [self.mention] * 24))
        self.assertEqual(sum(results), 1)
        self.assertEqual(self.db.stats(), (1, 1, 1))

    def test_mutations_and_local_dates(self):
        midnight = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        yesterday = (midnight - timedelta(seconds=1)).astimezone(timezone.utc)
        self.db.insert(self.mention)
        self.db.insert(replace(self.mention, dedup="old", created=yesterday))
        self.assertEqual(self.db.stats(), (2, 1, 2))
        newest, oldest = self.db.list()
        self.db.set_read(newest.id, True)
        self.db.set_favorite(newest.id, True)
        self.assertEqual(self.db.stats(), (2, 1, 1))
        self.assertEqual(self.db.list(tab="Unread"), [oldest])
        self.assertEqual(self.db.list(tab="Favorites")[0].id, newest.id)
        self.db.set_read(newest.id, False)
        self.db.set_favorite(newest.id, False)
        self.assertEqual(self.db.list(), [newest, oldest])
        self.db.delete(newest.id)
        self.assertEqual(self.db.list(), [oldest])
        self.db.clear()
        self.assertEqual(self.db.stats(), (0, 0, 0))

    def test_literal_search_and_pagination(self):
        self.db.insert(self.mention)
        self.db.insert(replace(self.mention, dedup="other", content="100% 🍓"))
        self.assertEqual(len(self.db.list("CLOUD CLUB")), 2)
        self.assertEqual(len(self.db.list("CAFÉ")), 1)
        self.assertEqual(len(self.db.list("%")), 1)
        self.assertEqual(len(self.db.list("🍓")), 1)
        self.assertEqual(self.db.list("' OR 1=1 --"), [])
        self.assertEqual(self.db.list("_"), [])
        self.assertEqual(self.db.list(limit=1, offset=1)[0].content, self.mention.content)

    def test_retention(self):
        self.db.insert(self.mention)
        old = self.mention.created - timedelta(days=8)
        self.db.insert(replace(self.mention, created=old, dedup="old"))
        self.assertEqual(self.db.prune(0), 0)
        self.assertEqual(self.db.prune(7), 1)
        self.assertEqual(self.db.list()[0].dedup, self.mention.dedup)

    def test_exports(self):
        self.db.insert(
            replace(
                self.mention,
                sender=" +1",
                title="=9+1",
                server="-2",
                content='@Karu "snacks", please\n🍓',
            )
        )
        path = self.path.with_suffix(".csv")
        self.assertEqual(self.db.export(path), 1)
        with path.open(encoding="utf-8-sig", newline="") as stream:
            (row,) = csv.DictReader(stream)
        self.assertEqual(row["status"], "Captured")
        for key in ("content", "title", "sender", "server"):
            self.assertTrue(row[key].startswith("'"))
        path = path.with_suffix(".json")
        self.assertEqual(self.db.export(path), 1)
        (row,) = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(row["content"], '@Karu "snacks", please\n🍓')
        self.assertEqual(row["status"], "Captured")
        self.assertIs(row["is_read"], False)
        self.assertNotIn("dedup", row)
        self.db.clear()
        self.assertEqual(self.db.export(path), 0)
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), [])
        with self.assertRaises(ValueError):
            self.db.export(self.path)


if __name__ == "__main__":
    unittest.main()
