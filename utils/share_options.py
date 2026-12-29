"""Validated, per-network preferences for the terminal's Telegram post."""

from __future__ import annotations

import hashlib
import re
import unicodedata
from dataclasses import asdict, dataclass, replace
from datetime import date

from utils.user_sources import atomic_document, data_dir, personal_data_write, read_document


def _caption(value):
    # Plain labels only. A post must not introduce another link or terminal escapes.
    return (
        isinstance(value, str)
        and 0 < len(value) <= 80
        and value.strip() == value
        and all(ch in " -،!؟٬:|+()‌️" or unicodedata.category(ch)[0] in "LMNS" for ch in value)
    )


@dataclass(frozen=True)
class ShareOptions:
    limit: int = 10
    title: str = "پروکسی‌های تست‌شده تلگرام"
    label: str = "پروکسی شماره {n}"
    channel: str = "@SymexVPN"
    show_date: bool = False
    show_latency: bool = False
    show_type: bool = False
    skip_previous: bool = False

    def __post_init__(self):
        if type(self.limit) is not int or self.limit not in (3, 5, 10):
            raise ValueError("Choose 3, 5 or 10 links.")
        if not _caption(self.title):
            raise ValueError("Use a plain title of 1 to 80 characters.")
        if (
            not isinstance(self.label, str)
            or self.label.count("{n}") != 1
            or not _caption(self.label.replace("{n}", "10"))
        ):
            raise ValueError("Use a short plain label containing {n} exactly once.")
        if not isinstance(self.channel, str) or (
            self.channel and not re.fullmatch(r"@[a-zA-Z][a-zA-Z0-9_]{3,30}[a-zA-Z0-9]", self.channel)
        ):
            raise ValueError("Enter @channel (5 to 32 letters, numbers or underscores) or - to hide.")
        if any(
            type(v) is not bool
            for v in (self.show_date, self.show_latency, self.show_type, self.skip_previous)
        ):
            raise ValueError("Use true or false for share switches.")


def jalali(day: date) -> str:
    """Convert the local observation day to the contemporary Iranian calendar."""
    # Anchor 979/01/01. Each 33-year cycle has 8 leap years in this period.
    elapsed = (day - date(1600, 3, 20)).days
    cycles, remaining = divmod(elapsed, 12053)
    blocks, remaining = divmod(remaining, 1461)
    year = 979 + 33 * cycles + 4 * blocks
    if remaining >= 366:
        extra, remaining = divmod(remaining - 1, 365)
        year += extra
    if remaining < 186:
        month, offset = divmod(remaining, 31)
        month += 1
    else:
        month, offset = divmod(remaining - 186, 30)
        month += 7
    return f"{year:04d}/{month:02d}/{offset + 1:02d}"


def _folder(config):
    network = hashlib.sha256(config.scan.network.encode()).hexdigest()
    return data_dir(config) / "telegram-share" / network


def load(config):
    raw = read_document(_folder(config) / "options.json", {})
    if not isinstance(raw, dict) or raw.keys() - ShareOptions.__dataclass_fields__.keys():
        raise ValueError("Invalid terminal post settings.")
    return ShareOptions(**raw)


def _previous_file(config, mode):
    return _folder(config) / ("webproxy.json" if mode == "webproxy" else "mtproto.json")


def previous(config, mode):
    values = read_document(_previous_file(config, mode), [])
    if (
        not isinstance(values, list)
        or len(values) > 10
        or any(not isinstance(x, str) or not re.fullmatch("[a-f0-9]{64}", x) for x in values)
    ):
        raise ValueError("Invalid clipboard history.")
    return set(values)


def record(config, mode, ids):
    # Never write links, secrets or the clipboard text to this history.
    atomic_document(_previous_file(config, mode), ids)


def save(config, options):
    with personal_data_write(config, operation="share-settings"):
        atomic_document(_folder(config) / "options.json", asdict(options))
        if not options.skip_previous:
            for mode in ("mtproto", "webproxy"):
                _previous_file(config, mode).unlink(missing_ok=True)


def configure(config):
    """Edit one network's preferences without exposing any saved proxy links."""
    try:
        options = load(config)
    except ValueError:
        print("Invalid share settings. Save a new template to recover.")
        options = ShareOptions()
    toggles = {"5": "show_date", "6": "show_latency", "7": "show_type", "8": "skip_previous"}
    while True:
        print(
            f"\nTelegram post | {config.scan.network}\n"
            f"1 Links   {options.limit}\n2 Title   {options.title}\n3 Label   {options.label}\n"
            f"4 Channel {options.channel or 'hidden'}"
        )
        for key, name in zip(toggles, ("Jalali date", "Latency (P95)", "Proxy type", "Skip last copy")):
            print(f"{key} {name}  {'ON' if getattr(options, toggles[key]) else 'OFF'}")
        key = input("Choose 1-8 | 9 Defaults | S Save | Enter Cancel > ").strip().lower()
        if not key:
            return
        if key == "s":
            save(config, options)
            print("Terminal template saved for this network.")
            return
        try:
            if key in toggles:
                field = toggles[key]
                options = replace(options, **{field: not getattr(options, field)})
            elif key == "1":
                limit = input("Maximum links [3/5/10] > ").strip()
                if limit not in ("3", "5", "10"):
                    raise ValueError("Choose 3, 5 or 10 links.")
                options = replace(options, limit=int(limit))
            elif key == "2":
                options = replace(options, title=input("Post title > ").strip())
            elif key == "3":
                options = replace(options, label=input("Link label with {n} for the number > ").strip())
            elif key == "4":
                channel = input("@channel or - to hide > ").strip()
                if not channel:
                    continue
                if channel != "-" and not channel.startswith("@"):
                    channel = "@" + channel
                options = replace(options, channel="" if channel == "-" else channel)
            elif key == "9":
                options = ShareOptions()
            else:
                print("Choose 1-9 or S.")
        except ValueError as exc:
            print(exc)
