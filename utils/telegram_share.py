"""Explicit local clipboard action for the Telegram results just displayed."""

from __future__ import annotations

import base64
import hashlib
import os
import shutil
import subprocess
import sys
import time
from contextlib import contextmanager
from datetime import date

from utils import share_options
from utils.evidence import saved_evidence_status
from utils.process_lock import OutputRootBusy
from utils.recheck_state import apply_rechecks
from utils.share_options import ShareOptions, configure
from utils.user_sources import personal_data_write

_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
_MARKERS = ("1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣", "6️⃣", "7️⃣", "8️⃣", "9️⃣", "🔟")
_OPERATORS = {
    "mci": "همراه اول",
    "hamrahaval": "همراه اول",
    "hamraheaval": "همراه اول",
    "irancell": "ایرانسل",
    "mtn": "ایرانسل",
    "rightel": "رایتل",
    "wifi": "وای‌فای",
    "mobile": "اینترنت همراه",
    "default": "نامشخص",
}


def _format(network, selected, options):
    name = _OPERATORS.get(network.lower().replace("-", "").replace("_", ""), network)
    tested = max(row["tested_at"] for row in selected)
    clock = time.strftime("%H:%M", time.localtime(tested)).translate(_DIGITS)
    if options.show_date:
        day = share_options.jalali(date.fromtimestamp(tested)).translate(_DIGITS)
        clock = f"{clock} · {day}"
    count = str(len(selected)).translate(_DIGITS)
    success = (
        f"✅ هر {count} پروکسی با موفقیت متصل شدند."
        if len(selected) > 1
        else "✅ ۱ پروکسی با موفقیت متصل شد."
    )
    items = []
    for i, row in enumerate(selected):
        label = options.label.replace("{n}", str(i + 1).translate(_DIGITS))
        if options.show_type:
            label += " · " + row["kind"]
        if options.show_latency:
            label += f" · P95 {row['p95_ms']:.0f} ms"
        items.append(f"{_MARKERS[i]} {label}\n{row['link']}")
    post = (
        f"🚀 **{options.title}**\n\n"
        f"📡 اپراتور: {name}\n🕐 زمان تست: {clock}\n{success}\n\n"
        "**لیست پروکسی‌ها:**\n\n"
        + "\n\n".join(items)
        + "\n\n⚠️ توجه: پروکسی‌ها در زمان تست فعال بوده‌اند؛ پایداری اتصال در ساعات آینده تضمین‌شده نیست."
    )
    if options.channel:
        post += f"\n\n📌 پروکسی‌های جدید و تست‌شده:\n{options.channel}"
    return post


def _select(rows, mode, network, folder, max_age_seconds, *, options, previous=(), checked=None):
    """Only include displayed rows. A spot check can narrow the selection, never extend its lifetime."""
    from dashboard.data import _safe_action, _strict_qualified
    from tester.secrets import decode_secret
    from utils.scan_state import deserialize_proxy

    if mode not in ("mtproto", "telegram", "webproxy"):
        return []
    displayed = [dict(r) for r in rows[:10] if isinstance(r, dict) and not r.get("last_recheck_failed")]
    apply_rechecks(folder, displayed)
    now = time.time()
    selected = []
    seen = set(previous) if options.skip_previous else set()
    for row in displayed:
        if (
            not isinstance(row.get("server"), str)
            or row.get("provisional") is not False
            or row.get("last_recheck_failed")
            or row.get("network", network) != network
            or saved_evidence_status(row, now=now, max_age_seconds=max_age_seconds) != "fresh"
            or row["latest_observed_at"] > now
            or (
                "_choice_expires_at" in row
                and (
                    type(row["_choice_expires_at"]) not in (float, int) or not now < row["_choice_expires_at"]
                )
            )
            or not _strict_qualified(row)
            or (row.get("protocol") == "webproxy") != (mode == "webproxy")
        ):
            continue
        link = _safe_action(row, "webproxy" if mode == "webproxy" else "telegram", require_secret=True)
        if not link:
            continue
        # Keep the exact scan ID for a targeted recheck. Treat alternative
        # spellings of one MTProto secret as duplicates in the clipboard.
        try:
            proxy = deserialize_proxy(
                {
                    "kind": "webproxy" if mode == "webproxy" else "mtproto",
                    "protocol": "webproxy" if mode == "webproxy" else "mtproto",
                    "server": row["server"],
                    "port": row["port"],
                    "secret": row["secret"],
                }
            )
        except ValueError:
            continue
        identity = hashlib.sha256(proxy.key().encode()).hexdigest()
        if mode != "webproxy":
            proxy.secret = decode_secret(proxy.secret).encoded
        duplicate_id = hashlib.sha256(proxy.key().encode()).hexdigest()
        if duplicate_id in seen:
            continue
        tested, latency = row["latest_observed_at"], row["telegram_p95_ms"]
        if checked is not None:
            probe = checked.get(identity)
            if not probe or not tested <= probe["tested_at"] <= now < probe["expires_at"]:
                continue
            tested, latency = probe["tested_at"], probe["p95_ms"]
        seen.add(duplicate_id)
        selected.append(
            {
                "link": link,
                "identity": identity,
                "duplicate_id": duplicate_id,
                "kind": "Telegram WEB" if mode == "webproxy" else "MTProto",
                "tested_at": tested,
                "p95_ms": latency,
            }
        )
        if len(selected) == options.limit:
            break
    return selected


def share_text(rows, mode, network, folder, max_age_seconds, *, options=ShareOptions(), previous=()):
    """Build a fresh post with the default or a supplied template. No side effects."""
    selected = _select(rows, mode, network, folder, max_age_seconds, options=options, previous=previous)
    return _format(network, selected, options) if selected else ""


def _pipe(command, text):
    try:
        result = subprocess.run(
            command,
            input=text.encode("utf-8"),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=5,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return result.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def copy_text(text):
    """Keep links out of child arguments and on-screen fallback messages."""
    if not text:
        return False
    if sys.platform == "win32":
        return _pipe(
            [
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                "$ErrorActionPreference='Stop'; [Console]::InputEncoding=[Text.Encoding]::UTF8; "
                "Set-Clipboard -Value ([Console]::In.ReadToEnd())",
            ],
            text,
        )
    if "TERMUX_VERSION" in os.environ or "/com.termux/" in os.environ.get("PREFIX", ""):
        # Termux 0.118.3 accepts OSC 52 up to 8192 characters on its local terminal.
        payload = base64.b64encode(text.encode("utf-8")).decode("ascii")
        if (
            len(payload) + 6 <= 8192
            and sys.stdout.isatty()
            and not any(os.environ.get(key) for key in ("TMUX", "STY", "SSH_CONNECTION"))
        ):
            sys.stdout.write(f"\x1b]52;c;{payload}\x07")
            sys.stdout.flush()
            return True
        setter = shutil.which("termux-clipboard-set")
        return bool(setter and _pipe([setter], text))
    for command in (
        ["pbcopy"],
        ["wl-copy"],
        ["xclip", "-selection", "clipboard"],
        ["xsel", "--clipboard", "--input"],
    ):
        if shutil.which(command[0]) and _pipe(command, text):
            return True
    return False


@contextmanager
def _key_reader():
    if sys.platform == "win32":
        import msvcrt

        def read_key():
            key = msvcrt.getwch()
            if key in ("\x00", "\xe0"):
                # Windows sends extended keys as two units. Their scan codes
                # may look exactly like "C" (F9) or Ctrl+S (Alt+R).
                msvcrt.getwch()
                return None
            return key

        yield read_key
        return
    import termios

    fd = sys.stdin.fileno()
    original = termios.tcgetattr(fd)
    active = termios.tcgetattr(fd)
    active[0] &= ~termios.IXON
    active[3] &= ~(termios.ICANON | termios.ECHO)
    active[6][termios.VMIN], active[6][termios.VTIME] = 1, 0
    try:
        termios.tcsetattr(fd, termios.TCSANOW, active)
        yield lambda: sys.stdin.read(1)
    finally:
        termios.tcsetattr(fd, termios.TCSANOW, original)


def remember(config, mode, folder, results):
    """A shallow config copy shares this one-command queue with its caller."""
    pending = getattr(config, "_share_pending", None)
    if pending is None or mode == "web" or not results:
        return
    rows = [r if isinstance(r, dict) else r.to_dict() for r in results[:10]]
    pending.append((rows, mode, config.scan.network, folder, config.output.proof_max_age_minutes * 60))


def remember_choices(config, mode, result):
    from scan import mode_folder

    if result.get("network") != config.scan.network or result.get("status") != "ready":
        return
    rows = [
        dict(item["proof"], _choice_expires_at=item["expires_at"])
        for item in result["choices"]
        if item.get("link") and item.get("proof")
    ]
    remember(config, mode, mode_folder(config, mode), rows)


def begin(config):
    config._share_pending = [] if sys.stdin.isatty() and sys.stdout.isatty() else None


def _action():
    with _key_reader() as read:
        print("Ctrl+S / C: Copy Telegram list | Enter: Continue")
        print("P: Preview | T: Template | R: Retest up to 3, then preview", flush=True)
        while True:
            key = read()
            if key in ("", "\r", "\n", "\x1b", "\x03", "\x04"):
                return None
            if key in ("\x13", "c", "C"):
                return "copy"
            if key in ("p", "P", "t", "T", "r", "R"):
                return key.lower()


def _retest(config, mode, selected):
    from utils.quick_choice import compare_choices, live_choice

    ids = [item["identity"] for item in selected[:3]]
    result = live_choice(compare_choices(config, mode=mode, candidate_ids=ids))
    if result["status"] != "ready" or result["network"] != config.scan.network:
        return {}
    return {item["candidate_id"]: item for item in result["choices"] if item["candidate_id"] in ids}


def _selection(config, snapshot, checked):
    _, mode, network, _, _ = snapshot
    if config.scan.network != network:
        raise ValueError("Network changed")
    options = share_options.load(config)
    previous = share_options.previous(config, mode) if options.skip_previous else ()
    selected = _select(*snapshot, options=options, previous=previous, checked=checked)
    return options, selected


def _copy_current(config, snapshot, checked, preview):
    # Do not hold locks during interactive input. Freeze state only for the final
    # freshness check, clipboard transfer and, if enabled, history replacement.
    with personal_data_write(config, operation="share"):
        options, selected = _selection(config, snapshot, checked)
        if not selected:
            print("No fresh links left after filters. Check T or run a new scan.")
            return
        text = _format(snapshot[2], selected, options)
        if preview is not None and text != preview:
            print("Preview changed or expired. Nothing copied. Open the results again.")
            return
        if not copy_text(text):
            print("Clipboard unavailable. Use the copy button in the dashboard.")
            return
        print("Telegram list sent to clipboard.")
        if options.skip_previous:
            try:
                share_options.record(config, snapshot[1], [item["duplicate_id"] for item in selected])
            except OSError:
                print("Could not save duplicate filters for the next copy.")


def offer(config):
    """Called after the scan releases all locks. No prompt for jobs or redirected input."""
    pending = getattr(config, "_share_pending", None)
    config._share_pending = None
    if not pending:
        return
    snapshot = pending[-1]
    if not share_text(*snapshot):
        return
    checked = preview = None
    try:
        while action := _action():
            if action == "t":
                configure(config)
                if preview is None:
                    continue
                action = "p"
            if action == "copy":
                _copy_current(config, snapshot, checked, preview)
                return
            options, selected = _selection(config, snapshot, checked)
            if not selected:
                print("No fresh links left after filters. Check T or run a new scan.")
                return
            if action == "r":
                checked = _retest(config, snapshot[1], selected)
                options, selected = _selection(config, snapshot, checked)
                if not selected:
                    print("No new complete checks for these rows. Run a fresh scan.")
                    return
            preview = _format(snapshot[2], selected, options)
            print(preview)
    except (EOFError, KeyboardInterrupt):
        print("Copy cancelled.")
    except OutputRootBusy:
        print("Another task is active. Retry after it finishes.")
    except ValueError:
        print("Check the template settings and saved results before retrying.")
    except OSError:
        print("Use the copy button in the dashboard.")
