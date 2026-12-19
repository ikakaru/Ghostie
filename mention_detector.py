"""Conservative heuristics for visible Discord toast text."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timezone

from notification_listener import Toast


@dataclass(frozen=True, slots=True)
class Mention:
    dedup: str
    source: str
    created: datetime
    title: str
    content: str
    classification: str
    sender: str | None = None
    server: str | None = None
    channel: str | None = None
    is_read: bool = False
    favorite: bool = False
    id: int | None = None


_EDITIONS = ("Discord", "Discord PTB", "Discord Canary")
_NAMES = {label.casefold(): label for label in _EDITIONS}
_APP_IDS = {}
for _label in _EDITIONS:
    _slug = _label.replace(" ", "").casefold()
    _NAMES[_slug] = _label
    _APP_IDS[f"com.squirrel.{_slug}.{_slug}"] = _label


def is_discord(name: str, app_id: str, source: str = "Any Discord") -> bool:
    """Match exact Windows app metadata, never a string in the notification body."""
    edition = _APP_IDS.get(app_id.casefold()) or _NAMES.get(name.strip().casefold())
    return edition is not None and source in ("Any Discord", edition)


_TITLES = (
    re.compile(r"(?P<sender>.+?) \(#(?P<channel>[^\s,()]+)(?:,\s*(?P<server>.+))?\)"),
    re.compile(r"(?P<sender>.+?) in #(?P<channel>[^\s,()]+)(?: \((?P<server>.+)\))?"),
)
_MENTION = re.compile(r"\bmention(?:s|ed) you\b", re.IGNORECASE)
_GROUPS = ("everyone", "here")
# Discord isolates each interpolated name, including the #channel. Keep
# ZWJ, ZWNJ, emoji tags and variation selectors intact.
_FORMATTING = str.maketrans("", "", "\u061c\u200b\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2060\u2066\u2067\u2068\u2069\ufeff")


def _clean(value: str) -> str:
    return value.translate(_FORMATTING).strip()


def _metadata(title: str) -> dict:
    for pattern in _TITLES:
        match = pattern.fullmatch(title.strip())
        if match:
            parts = match.groupdict()
            parts["sender"] = (
                re.sub(r"\s+mention(?:s|ed) you$", "", parts["sender"], flags=re.IGNORECASE).strip()
                or None
            )
            return parts
    return {}


def _has_tag(text: str, name: str) -> bool:
    # Exclude addresses, longer usernames and continuations like @karu.art.
    return bool(re.search(r"(?<![\w@])@" + re.escape(name) + r"(?!\w|\.\w)", text))


def detect(
    toast: Toast, aliases: tuple[str, ...] = (), mode: str = "Likely mentions", groups: bool = False
) -> Mention | None:
    """Classify visible cues only. Even an exact @name can be a quotation."""
    if not is_discord(toast.source, toast.app_id):
        return None
    title, body = _clean(toast.title), _clean(toast.body)
    if not (title or body):
        return None
    fields = _metadata(title)
    # Drop only complete leading title elements, never substrings in a message.
    while title and body:
        first, _, rest = body.partition("\n")
        if first.strip() != title:
            break
        body = rest.lstrip()
    if not toast.body.strip() and not fields:
        body = title  # A single unstructured line can be the message itself.
    text = f"{title}\n{body}".casefold()
    names = {_clean(name).lstrip("@").casefold() for name in aliases}
    likely = any(_has_tag(text, name) for name in names.difference({"", *_GROUPS}))
    if mode in ("Likely mentions", "All Discord"):
        likely = likely or bool(_MENTION.search(text))
        if groups and not likely:
            likely = any(_has_tag(text, name) for name in _GROUPS)
    if not likely and mode != "All Discord":
        return None
    created = toast.created.astimezone(timezone.utc)
    return Mention(
        dedup=f"{toast.notification_id}:{created.isoformat()}",
        source=toast.source or toast.app_id,
        created=created,
        title=title,
        content=body,
        classification="Likely" if likely else "Possible",
        **fields,
    )
