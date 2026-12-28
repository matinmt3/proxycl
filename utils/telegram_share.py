"""Explicit local clipboard action for the Telegram results just displayed."""

from __future__ import annotations

import base64
import os
import shutil
import subprocess
import sys
import time
from contextlib import contextmanager

from utils.evidence import saved_evidence_status
from utils.recheck_state import apply_rechecks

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


def _format(network, links, tested):
    name = _OPERATORS.get(network.lower().replace("-", "").replace("_", ""), network)
    clock = time.strftime("%H:%M", time.localtime(tested)).translate(_DIGITS)
    count = str(len(links)).translate(_DIGITS)
    success = (
        f"✅ هر {count} پروکسی با موفقیت متصل شدند." if len(links) > 1 else "✅ ۱ پروکسی با موفقیت متصل شد."
    )
    items = "\n\n".join(
        f"{_MARKERS[i]} پروکسی شماره {str(i + 1).translate(_DIGITS)}\n{link}" for i, link in enumerate(links)
    )
    return (
        "🚀 **پروکسی‌های تست‌شده تلگرام**\n\n"
        f"📡 اپراتور: {name}\n🕐 زمان تست: {clock}\n{success}\n\n"
        f"**لیست پروکسی‌ها:**\n\n{items}\n\n"
        "⚠️ توجه: پروکسی‌ها در زمان تست فعال بوده‌اند؛ پایداری اتصال در ساعات آینده تضمین‌شده نیست.\n\n"
        "📌 پروکسی‌های جدید و تست‌شده:\n@SymexVPN"
    )


def share_text(rows, mode, network, folder, max_age_seconds):
    """Recheck the displayed records at keystroke time, without substituting new rows."""
    from dashboard.data import _safe_action, _strict_qualified

    if mode not in ("mtproto", "telegram", "webproxy"):
        return ""
    displayed = [dict(r) for r in rows[:10] if not r.get("last_recheck_failed")]
    apply_rechecks(folder, displayed)
    now = time.time()
    links = []
    tested = 0
    for row in displayed:
        if (
            row.get("provisional") is not False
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
        if link and link not in links:
            links.append(link)
            tested = max(tested, row["latest_observed_at"])
    return _format(network, links, tested) if links else ""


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


def offer(config):
    """Called after the scan releases all locks. No prompt for jobs or redirected input."""
    pending = getattr(config, "_share_pending", None)
    config._share_pending = None
    if not pending:
        return
    snapshot = pending[-1]
    if not share_text(*snapshot):
        return
    try:
        with _key_reader() as read:
            print("Ctrl+S / C: Copy Telegram list | Enter: Continue", flush=True)
            while True:
                key = read()
                if key in ("", "\r", "\n", "\x1b", "\x03", "\x04"):
                    return
                if key in ("\x13", "c", "C"):
                    break
        text = share_text(*snapshot)
        if not text:
            print("No fresh confirmed results left. Run a new scan.")
        elif copy_text(text):
            print("Telegram list sent to clipboard.")
        else:
            print("Clipboard unavailable. Use the copy button in the dashboard.")
    except (EOFError, OSError):
        print("Use the copy button in the dashboard.")
