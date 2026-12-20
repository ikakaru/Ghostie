"""Local SQLite history shared by the listener and the Tk thread."""

from __future__ import annotations

import csv
import json
import sqlite3
import tempfile
import threading
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

from mention_detector import Mention


_SCHEMA = """
CREATE TABLE IF NOT EXISTS mentions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    dedup TEXT NOT NULL UNIQUE,
    created TEXT NOT NULL,
    source TEXT NOT NULL,
    title TEXT NOT NULL,
    content TEXT NOT NULL,
    sender TEXT, server TEXT, channel TEXT,
    classification TEXT NOT NULL,
    is_read INTEGER NOT NULL DEFAULT 0,
    favorite INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS newest ON mentions(created DESC, id DESC);
"""
_ORDER = " ORDER BY created DESC, id DESC"
_FILTERS = {"All Pings": "1", "Unread": "is_read=0", "Favorites": "favorite=1"}
_FIELDS = (
    "id",
    "created",
    "source",
    "sender",
    "server",
    "channel",
    "title",
    "content",
    "classification",
    "status",
    "is_read",
    "favorite",
)


def _stamp(dt: datetime) -> str:
    # Fixed-width UTC strings allow indexed date comparisons in SQLite.
    return dt.astimezone(timezone.utc).isoformat(timespec="microseconds")


def _record(row: sqlite3.Row) -> dict:
    result = dict(row)
    result["is_read"] = bool(row["is_read"])
    result["favorite"] = bool(row["favorite"])
    return result


def _csv_value(value):
    """Keep user-controlled strings from becoming spreadsheet formulas."""
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


class Database:
    def __init__(self, path: Path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.create_function("fold", 1, str.casefold, deterministic=True)
        self._db.execute("PRAGMA secure_delete=ON")
        self._db.executescript(_SCHEMA)

    def _write(self, sql: str, params=()) -> int:
        with self._lock, self._db:
            return self._db.execute(sql, params).rowcount

    def insert(self, mention: Mention) -> bool:
        return (
            self._write(
                """INSERT INTO mentions (dedup,created,source,title,content,sender,server,
                                      channel,classification,is_read,favorite)
               VALUES (?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(dedup) DO NOTHING""",
                (
                    mention.dedup,
                    _stamp(mention.created),
                    mention.source,
                    mention.title,
                    mention.content,
                    mention.sender,
                    mention.server,
                    mention.channel,
                    mention.classification,
                    mention.is_read,
                    mention.favorite,
                ),
            )
            == 1
        )

    def list(
        self, search: str = "", tab: str = "All Pings", limit: int = 20, offset: int = 0
    ) -> list[Mention]:
        params = []
        if tab == "Today":
            start = datetime.combine(date.today(), time.min)
            sql = "SELECT * FROM mentions WHERE created>=? AND created<?"
            params.extend((_stamp(start), _stamp(start + timedelta(days=1))))
        else:
            sql = "SELECT * FROM mentions WHERE " + _FILTERS[tab]
        if search.strip():
            # Metadata is parsed from title. instr keeps % and _ literal.
            sql += " AND instr(fold(title || char(10) || content), ?) > 0"
            params.append(search.strip().casefold())
        with self._lock:
            rows = self._db.execute(
                sql + _ORDER + " LIMIT ? OFFSET ?", (*params, limit, offset)
            ).fetchall()
        result = []
        for row in rows:
            values = _record(row)
            values["created"] = datetime.fromisoformat(row["created"])
            result.append(Mention(**values))
        return result

    def stats(self) -> tuple[int, int, int]:
        # Convert local midnights separately so DST changes work correctly.
        start = datetime.combine(date.today(), time.min)
        with self._lock:
            row = self._db.execute(
                """SELECT count(*), count(*) FILTER (WHERE created>=? AND created<?),
                          count(*) FILTER (WHERE is_read=0) FROM mentions""",
                (_stamp(start), _stamp(start + timedelta(days=1))),
            ).fetchone()
        return tuple(row)

    def set_read(self, id: int, value: bool) -> None:
        self._write("UPDATE mentions SET is_read=? WHERE id=?", (value, id))

    def mark_all_read(self) -> int:
        return self._write("UPDATE mentions SET is_read=1 WHERE is_read=0")

    def set_favorite(self, id: int, value: bool) -> None:
        self._write("UPDATE mentions SET favorite=? WHERE id=?", (value, id))

    def delete(self, id: int) -> None:
        self._write("DELETE FROM mentions WHERE id=?", (id,))

    def clear(self) -> None:
        self._write("DELETE FROM mentions")

    def prune(self, days: int) -> int:
        if days <= 0:
            return 0
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        return self._write("DELETE FROM mentions WHERE created<?", (_stamp(cutoff),))

    def export(self, path: Path) -> int:
        """Write an atomic snapshot, releasing SQLite before doing file I/O."""
        path = Path(path)
        suffix = path.suffix.lower()
        if suffix not in (".json", ".csv"):
            raise ValueError("Choose a .csv or .json file.")
        with self._lock:
            rows = self._db.execute("SELECT * FROM mentions" + _ORDER).fetchall()
        path.parent.mkdir(parents=True, exist_ok=True)
        encoding = "utf-8-sig" if suffix == ".csv" else "utf-8"
        temp = tempfile.NamedTemporaryFile(
            "w", encoding=encoding, newline="", dir=path.parent, delete=False
        )
        try:
            with temp as stream:
                if suffix == ".csv":
                    writer = csv.writer(stream)
                    writer.writerow(_FIELDS)
                else:
                    stream.write("[")
                for index, row in enumerate(rows):
                    data = _record(row)
                    data.pop("dedup")
                    data["status"] = "Captured"
                    if suffix == ".csv":
                        writer.writerow(_csv_value(data[key]) for key in _FIELDS)
                    else:
                        if index:
                            stream.write(",")
                        stream.write("\n")
                        json.dump(data, stream, ensure_ascii=False)
                if suffix == ".json":
                    stream.write("\n]\n")
            Path(temp.name).replace(path)
        except BaseException:
            Path(temp.name).unlink(missing_ok=True)
            raise
        return len(rows)

    def close(self) -> None:
        with self._lock:
            self._db.close()
