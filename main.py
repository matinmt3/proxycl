"""REVMAMAD: independently verify and rank MTProto and web proxies."""

from __future__ import annotations

import argparse
import json
import logging
import math
import os
import re
import shutil
import sys
import textwrap
from collections import Counter
from copy import copy
from dataclasses import replace
from pathlib import Path

from config.loader import AppConfig
from utils import telegram_share
from utils.logger import setup_logger
from version import __version__

PROJECT_ROOT = Path(__file__).resolve().parent
CONFIG_PATH = PROJECT_ROOT / "config" / "config.yaml"


class PipelineResults(list):
    """List-compatible results retaining stop state for the scheduler."""

    def __init__(self, outcome):
        super().__init__(outcome.results)
        self.interrupted = outcome.summary.get("interrupted", False)


def load_config(path: str | Path | None = None) -> AppConfig:
    personal = PROJECT_ROOT / ".revmamad" / "user-data" / "settings.yaml"
    selected = path if path is not None else personal if personal.is_file() else CONFIG_PATH
    config = AppConfig.load(selected)
    config._external_config = path is not None and Path(path).resolve() != CONFIG_PATH.resolve()
    if path is not None and Path(path).resolve() != CONFIG_PATH.resolve():
        config._user_data_dir = Path(path).resolve().parent / ".revmamad" / "user-data"
    return config


def _width() -> int:
    return max(20, min(80, shutil.get_terminal_size(fallback=(40, 24)).columns))


def _message(message: str):
    print(textwrap.fill(message, width=_width(), break_long_words=False, break_on_hyphens=False))


def print_banner():
    """Compact ASCII art fits a 32-column phone terminal and needs no fonts/packages."""
    glyphs = {
        "R": ("## ", "# #", "## ", "# #", "# #"),
        "E": ("###", "#  ", "## ", "#  ", "###"),
        "V": ("# #", "# #", "# #", "# #", " # "),
        "M": ("# #", "###", "###", "# #", "# #"),
        "A": (" # ", "# #", "###", "# #", "# #"),
        "D": ("## ", "# #", "# #", "# #", "## "),
    }
    width = _width()
    art = [" ".join(glyphs[letter][row] for letter in "REVMAMAD").rstrip() for row in range(5)]
    color = sys.stdout.isatty() and "NO_COLOR" not in os.environ and os.environ.get("TERM") != "dumb"
    start, end = ("\033[96m", "\033[0m") if color else ("", "")
    if shutil.get_terminal_size(fallback=(40, 24)).lines < 22:
        if width >= 31:
            print(start + "\n".join(art) + end)
        print(f"REVMAMAD v{__version__}")
        return
    print()
    print(start + "=" * min(width, 40))
    if width >= 31:
        print("\n".join(art))
    print(f"REVMAMAD v{__version__}")
    print(textwrap.fill("MTProto + Telegram WEB + HTTP / SOCKS", width=width))
    print("=" * min(width, 40) + end)


def _run_counts(proxies, results):
    verified = sum(r.success_rate > 0 and r.avg_latency_ms is not None for r in results)
    unsupported = sum(
        any(s.failure_reason.value == "unsupported_transport" for s in r.samples) for r in results
    )
    print()
    _message(
        f"Collected: {len(proxies)} | Tested: {len(results)} | Verified: {verified} | Unsupported: {unsupported}"
    )
    failures = Counter(s.failure_reason.value for r in results for s in r.samples if not s.success)
    if failures:
        _message(
            "Failed attempts: " + ", ".join(f"{reason}={count}" for reason, count in sorted(failures.items()))
        )


def run_pipeline(config: AppConfig, export: bool = True, *, mode: str = "mtproto", limit: int | None = None):
    # Keep HTTP/crypto imports lazy so --help, --version, and the dashboard work
    # independently of the scanner's optional installation state.
    from scan import run_scan

    outcome = run_scan(config, mode, limit, export)
    _message(f"Network: {config.scan.network} | Strategy: {outcome.summary.get('strategy', 'single')}")
    if outcome.summary.get("resumed"):
        _message("Resumed matching saved attempts; completed samples were not counted twice.")
    usage = outcome.summary.get("data_budget")
    if usage:
        _message(
            f"Application bytes this run: {usage['used_bytes']}/{usage['limit_bytes']} "
            f"(feeds {usage['feed_bytes']}, probes {usage['probe_bytes']})"
        )
    if outcome.summary.get("provisional"):
        _message("PROVISIONAL: the scan did not finish. Only completed observations are available so far.")
    if outcome.summary.get("time_budget_seconds") is not None:
        _message(
            f"Time budget: {outcome.summary['time_budget_seconds'] / 60:g} min | Candidate coverage: {outcome.summary.get('coverage_percent', 0):g}%"
        )
    reason = outcome.summary.get("stop_reason")
    if reason == "feed_data_budget":
        _message("Feed byte limit reached. A new scan with a larger budget can collect additional sources.")
    elif reason == "data_budget":
        _message("Probe byte limit reached. Resume the saved queue with a new byte allowance.")
    elif outcome.summary.get("budget_exhausted"):
        if outcome.summary.get("collection_complete") is False:
            _message("Time budget reached before collection finished. Start a fresh scan with more time.")
        else:
            _message(
                "Time budget reached. Finished samples are saved; use Resume to continue the candidate pool."
            )
    if outcome.summary.get("resume_refresh", {}).get("refreshed"):
        refreshed = outcome.summary["resume_refresh"]
        _message(
            f"Expired proof discarded: {refreshed.get('stale_candidates', 0)} candidates are being tested afresh; candidate order was preserved."
        )
    if "effective_workers" in outcome.summary:
        _message(
            f"Worker limit: {outcome.summary['effective_workers']} | Local pressure: {outcome.summary.get('pressure_reason', 'configured_limit')}"
        )
    if outcome.summary.get("strategy") == "staged":
        _message(
            f"Screened: {outcome.summary['prefilter_tested']} | Screen passed: {outcome.summary['prefilter_passed']} | Baseline finished: {outcome.summary['baseline_tested']}"
        )
        _message(
            f"Sustained finalists: {outcome.summary['finalist_completed']} / {outcome.summary['finalist_selected']} | Extra connections: {outcome.summary['finalist_attempts']}"
        )
        rejected = outcome.summary.get("prefilter_failure_counts", {})
        if rejected:
            _message(
                "Screening failures (not strict session attempts): "
                + ", ".join(f"{name}={count}" for name, count in sorted(rejected.items()))
            )
    if outcome.summary.get("interrupted"):
        _message(
            f"Stopped scan: {outcome.summary['tested']} / {outcome.summary['selected']} candidates have samples; "
            f"{outcome.summary['skipped']} untested. Showing the best verified results so far."
        )
        if outcome.summary["partial_tested"]:
            _message(
                "Interrupted retries retain finished samples. Success percentages use only finished attempts."
            )
    _message(
        f"Tested: {outcome.summary['tested']} | Verified: {outcome.summary['verified']} | Eligible: {outcome.summary['eligible']}"
    )
    if mode != "web":
        _message(
            f"Candidates with passing probes: {outcome.summary['transport_reachable']} | "
            f"Qualified Telegram sessions: {outcome.summary['strict_verified']}"
        )
        _message("Strict results need repeated authenticated sessions across the configured Telegram DCs.")
        if export:
            _message(f"All completed observations: {outcome.folder / 'observations.json'}")
    failures = outcome.summary["failure_counts"]
    if failures:
        _message("Failed attempts: " + ", ".join(f"{name}={count}" for name, count in failures.items()))
    failed_sources = sum(row.get("status") == "error" for row in outcome.source_reports)
    if failed_sources:
        _message(f"Unavailable sources: {failed_sources}. Other feeds continued.")
    if not outcome.summary["eligible"]:
        if outcome.summary.get("collected") == 0:
            if failed_sources and not any(r.get("fetched") for r in outcome.source_reports):
                _message("No source could be downloaded. Check your connection and source settings.")
            elif not outcome.summary.get("budget_exhausted"):
                _message("No candidates found. Add a link or enable a source in the dashboard.")
        elif outcome.summary.get("interrupted"):
            _message("No qualifying results yet. Resume the saved scan to finish testing.")
        else:
            _message("No candidates passed all checks. Review the failure counts before retrying.")
    return PipelineResults(outcome)


def print_summary(results, n: int = 10):
    print("\nRANK / SERVER / SCORE / SUCCESS / LATENCY")
    print("-" * min(_width(), 48))
    for i, result in enumerate(results[:n], 1):
        avg = f"{result.avg_latency_ms:.0f} ms" if result.avg_latency_ms is not None else "-"
        print(f"#{i} {result.proxy.server}:{result.proxy.port}")
        _message(f"  Score: {result.score:.3f} | Success: {result.success_rate:.0%} | Latency: {avg}")
    print()


def print_best10(results, output_folder: str, *, saved: bool = True, mode: str = "mtproto"):
    """Show up to ten verified proxies; a real scan may return fewer than ten."""
    healthy = [
        r
        for r in results
        if r.success_rate > 0
        and r.avg_latency_ms is not None
        and r.evidence_fresh()
        and (mode == "web" or r.strict_eligible)
    ]
    from benchmark.scorer import rank

    top = rank(healthy)[:10]
    print("\n" + "=" * min(_width(), 40))
    print(f"VERIFIED PROXIES: {len(top)} / 10")
    print("=" * min(_width(), 40))
    if len(top) < 10:
        _message(f"Showing {len(top)} verified proxies. Ten is the maximum, not a guaranteed count.")
        _message(
            "Network failures and your export filters can reduce this number. Check the failure counts above and try another source or network."
        )
    for i, result in enumerate(top, 1):
        print(
            f"\n#{i} {getattr(result.proxy, 'protocol', 'MTProto')} {result.proxy.server}:{result.proxy.port}"
        )
        if mode == "web":
            _message(f"Probe latency: {result.avg_latency_ms:.0f} ms")
        else:
            _message(
                f"Telegram RTT p95: {result.telegram_p95_ms:.0f} ms | "
                f"Median: {result.telegram_median_ms:.0f} ms | Jitter: {result.telegram_jitter_ms:.0f} ms"
            )
            _message(
                f"Authenticated reconnects: {result.strict_successes}/{result.attempts} | "
                f"Matched pongs: {result.ping_count} | DCs: {result.dc_ids_verified}"
            )
            _message(
                f"Reliability lower bound: {result.reliability_lower_bound:.1%} (95% Wilson). A short sample does not establish uptime."
            )
        _message(
            f"Pass rate: {result.success_rate:.0%} | Score: {result.score:.1%} | Samples: {result.attempts}"
        )
        if mode == "telegram":
            print(result.proxy.web_link())
        else:
            print(result.proxy.tg_link() if hasattr(result.proxy, "tg_link") else result.proxy.uri())
    print()
    if saved:
        _message(f"Saved to: {Path(output_folder) / 'best10_links.txt'}")
    return top


def _show_best(config, results, mode, *, saved=True):
    from scan import mode_folder

    folder = mode_folder(config, mode)
    top = print_best10(results, str(folder), saved=saved, mode=mode)
    telegram_share.remember(config, mode, folder, top)


def cmd_collect(config: AppConfig, *, mode: str = "mtproto", limit: int | None = None):
    from utils.process_lock import OutputRootLock
    from utils.user_sources import apply_user_sources

    with OutputRootLock(config.output.folder, operation="collect"):
        return _cmd_collect_unlocked(apply_user_sources(config), mode=mode, limit=limit)


def _cmd_collect_unlocked(config: AppConfig, *, mode: str = "mtproto", limit: int | None = None):
    from scan import select_candidates, validate_request

    validate_request(mode, limit)
    if mode in ("mtproto", "telegram"):
        from collector.collector import Collector

        collector = Collector(config)
    elif mode == "webproxy":
        from collector.telegram_webproxy import TelegramWebCollector

        collector = TelegramWebCollector(config)
    else:
        from webproxy.collector import WebCollector

        collector = WebCollector(config)
    print(
        f"[{mode.upper()}] Collected {len(select_candidates(collector.collect(), limit))} unique proxy candidates (not yet verified)."
    )


def cmd_benchmark(config: AppConfig, *, mode: str = "mtproto", limit: int | None = None):
    from exporter.exporter import eligible_results

    results = eligible_results(run_pipeline(config, export=False, mode=mode, limit=limit), config.output)
    _show_best(config, results, mode, saved=False)


def cmd_export(config: AppConfig, *, mode: str = "mtproto", limit: int | None = None):
    cmd_best10(config, mode=mode, limit=limit)


def cmd_recheck(config: AppConfig, *, mode: str = "mtproto", limit: int | None = None):
    from utils.process_lock import OutputRootLock

    with OutputRootLock(config.output.folder, operation="recheck"):
        return _cmd_recheck_unlocked(config, mode=mode, limit=limit)


def _cmd_recheck_unlocked(config: AppConfig, *, mode: str = "mtproto", limit: int | None = None):
    """Freshly probe up to twenty saved qualified endpoints on this network."""
    from config.loader import SourceConfig, WebSourceConfig
    from dashboard.data import _strict_qualified
    from exporter.exporter import Exporter
    from scan import mode_folder
    from utils.scan_state import deserialize_proxy

    folder = mode_folder(config, mode)
    candidate_file = folder / "recheck-candidates.txt"
    if not config.scan.resume:
        path = folder / "proxy.json"
        if not path.exists():
            raise ValueError("No saved candidates for this network/mode. Run best10 first.")
        if path.stat().st_size > 4 * 1024 * 1024 and (folder / "top10.json").is_file():
            path = folder / "top10.json"
        with path.open("rb") as stream:
            content = stream.read(4 * 1024 * 1024 + 1)
        if len(content) > 4 * 1024 * 1024:
            raise ValueError("Saved candidate list exceeds the recheck safety limit")
        rows = json.loads(content)
        if not isinstance(rows, list):
            raise ValueError("Invalid saved candidate list. Run a fresh best10 scan.")
        candidates = []
        for row in rows:
            if not isinstance(row, dict) or (mode != "web" and not _strict_qualified(row)):
                continue
            candidate = deserialize_proxy(
                {
                    "kind": "webproxy" if mode == "webproxy" else "web" if mode == "web" else "mtproto",
                    **({"protocol": row.get("protocol")} if mode == "webproxy" else {}),
                    **{
                        key: row[key]
                        for key in ("server", "port", "protocol" if mode == "web" else "secret")
                        if key in row
                    },
                    "source": "saved-top",
                }
            )
            candidates.append(candidate.uri() if mode == "web" else candidate.tg_link())
            if len(candidates) == 20:
                break
        if not candidates:
            raise ValueError("No qualified saved candidates. Run a fresh best10 scan.")
        Exporter(replace(config.output, folder=str(folder)))._write(
            candidate_file.name, "\n".join(candidates) + "\n"
        )
    elif not candidate_file.is_file():
        raise ValueError("No saved recheck candidate file. Start a fresh recheck.")
    prepared = copy(config)
    prepared.scan = replace(config.scan, source_health_enabled=False)
    source_type = WebSourceConfig if mode == "web" else SourceConfig
    selected_sources = [source_type("saved-top", "http_text", "file://" + str(candidate_file))]
    if mode == "web":
        prepared.web_sources = selected_sources
    elif mode == "webproxy":
        prepared.webproxy_sources = selected_sources
    else:
        prepared.sources = selected_sources
    prepared._scan_command = "recheck"
    return cmd_best10(prepared, mode=mode, limit=limit)


def transfer_pool(config, source_network, *, mode, limit=None):
    """Run the interrupted source pool from scratch on the selected network."""

    from scan import _checkpoint_store, _load_checkpoint, _resume_pointer
    from utils.process_lock import OutputRootLock
    from utils.scan_state import CompletedCheckpoint
    from utils.user_sources import apply_user_sources

    source_network = _network_name(source_network)
    config.scan.validate()
    if source_network == config.scan.network or config.scan.resume:
        raise ValueError("Choose a different destination network and start without --resume.")
    with OutputRootLock(config.output.folder, operation="network transfer"):
        destination = apply_user_sources(config)
        files = [_resume_pointer(destination, mode), _checkpoint_store(destination, mode).path]
        if mode == "web":
            files.append(_checkpoint_store(destination, mode, "sqlite").path)
        if any(path.exists() for path in files):
            try:
                _load_checkpoint(destination, mode)
            except CompletedCheckpoint:
                pass
            else:
                raise ValueError(
                    "The destination already has an interrupted scan. Resume it or choose a new network profile."
                )
        origin = copy(destination)
        origin.scan = replace(config.scan, network=source_network, refresh_stale_on_resume=True)
        _, pool, _ = _load_checkpoint(origin, mode)
        if not pool:
            raise ValueError("The saved source queue is empty.")
        prepared = copy(config)
        prepared._favourite_proxies = pool
        _message(
            f"Testing {len(pool)} saved candidates from {source_network} afresh on {config.scan.network}."
        )
        return cmd_best10(prepared, mode=mode, limit=limit)


def cmd_best10(config: AppConfig, *, mode: str = "mtproto", limit: int | None = None):
    from exporter.exporter import eligible_results

    results = run_pipeline(config, export=True, mode=mode, limit=limit)
    # Display exactly the candidates eligible for the saved best10 links file.
    _show_best(config, eligible_results(results, config.output), mode)
    return not getattr(results, "interrupted", False)


def cmd_dashboard(config: AppConfig, *, open_browser: bool = True) -> bool:
    """Serve the local dashboard with the standard library, including lite installs."""
    from dashboard.server import run
    from scan import network_folder

    controller = None
    folder = str(network_folder(config))
    if not getattr(config, "_dashboard_read_only", False) and config.dashboard.host in (
        "127.0.0.1",
        "localhost",
    ):
        from dashboard.control import ScanController as DashboardController
        from utils.scan_control import ScanController

        def execute(prepared, mode, limit, command, resume, stop_event):
            prepared._scan_controller = ScanController(stop_event=stop_event)
            prepared.scan.resume = resume
            try:
                if command == "quick-open":
                    from utils.quick_choice import quick_choice

                    return quick_choice(prepared, mode=mode, goal=prepared._quick_goal)
                if command == "compare":
                    from utils.quick_choice import compare_choices

                    return compare_choices(
                        prepared, mode=mode, goal=prepared._quick_goal, candidate_ids=prepared._compare_ids
                    )
                complete = (cmd_recheck if command == "recheck" else cmd_best10)(
                    prepared, mode=mode, limit=limit
                )
            except KeyboardInterrupt:
                stop_event.set()
                return False
            if complete is False:
                stop_event.set()
            return complete

        controller = DashboardController(config, execute)
        folder = config.output.folder
    elif not getattr(config, "_dashboard_read_only", False):
        _message("Scan controls require a loopback dashboard. This binding serves read-only results.")

    try:
        run(
            "127.0.0.1" if controller is not None else config.dashboard.host,
            config.dashboard.port,
            folder,
            open_browser=open_browser,
            max_age_seconds=config.output.proof_max_age_minutes * 60,
            **({"controller": controller} if controller is not None else {}),
        )
    except KeyboardInterrupt:
        print("\nDashboard stopped.")
    finally:
        if controller is not None:
            controller.close()
    return True


def cmd_add_webproxy(config, link):
    from utils.user_sources import SourceStore

    # An explicit external config's manual file remains a supported user-owned
    # interface. The shipped configuration uses the separate personal store.
    if getattr(config, "_external_config", False):
        from collector.telegram_webproxy import parse_feed
        from exporter.exporter import Exporter
        from telegram_webproxy.parser import parse_line
        from utils.process_lock import OutputRootLock

        source = next((s for s in config.webproxy_sources if s.enabled and s.url.startswith("file://")), None)
        proxy = parse_line(link, "manual-webproxy")
        if proxy is None:
            raise ValueError("Use a valid tg://webproxy link from a WEB operator")
        if source is not None:
            path = Path(source.url[len("file://") :])
            with OutputRootLock(config.output.folder, operation="manual-source"):
                if path.exists() and path.stat().st_size > 4 * 1024 * 1024:
                    raise ValueError("The manual WEB source exceeds 4 MiB")
                content = path.read_text(encoding="utf-8-sig") if path.exists() else ""
                if proxy.key() not in {p.key() for p in parse_feed(content, source.name)}:
                    Exporter(replace(config.output, folder=str(path.parent)))._write(
                        path.name, content.rstrip() + "\n" + proxy.tg_link() + "\n"
                    )
            _message("WEB link saved. Run: python main.py best10 --mode webproxy")
            return
    SourceStore(config).import_manual("webproxy", link, name="Personal WEB links")
    _message("WEB link saved. Run: python main.py best10 --mode webproxy")


def cmd_doctor(config, *, report=None):
    from scan import network_folder
    from utils.doctor import collect_diagnostics, write_diagnostics

    document = collect_diagnostics(config)
    path = Path(report) if report else network_folder(config) / "doctor-report.json"
    write_diagnostics(path, document)
    print(json.dumps(document, ensure_ascii=False, indent=2))
    _message(f"Redacted local report: {path}")
    return 0 if document["all_passed"] else 1


def cmd_sources(config, args):
    from utils.user_sources import SourceStore, read_document

    store = SourceStore(config)
    action = args.action
    if action == "list":
        result = store.list(args.mode)
    elif action == "export":
        result = store.export_document()
    elif action == "import":
        if args.file is None:
            raise ValueError("sources --action import requires --file")
        result = {"imported": store.import_document(read_document(args.file, {}))}
    elif action in ("enable", "disable"):
        if not args.source_id:
            raise ValueError("Choose --source-id from the source list")
        store.set_enabled(args.source_id, action == "enable")
        result = {"status": action}
    elif action == "add":
        if not args.url or not args.name:
            raise ValueError("sources --action add requires --name and --url")
        result = {
            "added": store.add_feed(
                args.mode, args.name, args.url, type=args.source_type, protocol=args.protocol
            )
        }
    elif action == "manual":
        if args.file is None:
            raise ValueError("sources --action manual requires --file with proxy links")
        with args.file.open("rb") as stream:
            content = stream.read(1024 * 1024 + 1)
        if len(content) > 1024 * 1024:
            raise ValueError("Manual links file exceeds 1 MiB")
        result = {
            "imported": store.import_manual(
                args.mode, content.decode("utf-8-sig"), args.name or "Personal links"
            )
        }
    else:
        raise ValueError("Unknown sources action")
    encoded = json.dumps(result, ensure_ascii=False, indent=2)
    if action == "export" and args.file:
        # Export is explicit: it contains complete user feed/link data.
        args.file.parent.mkdir(parents=True, exist_ok=True)
        with args.file.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(encoded + "\n")
        _message(f"Sources exported: {args.file}")
    else:
        print(encoded)


def _media_candidates(config, mode):
    from benchmark.scorer import rank, score_all
    from scan import mode_folder
    from utils.scan_state import deserialize_result

    if mode not in ("mtproto", "telegram", "webproxy"):
        raise ValueError("Media testing accepts freshly qualified MTProto or Telegram WEB proxies")
    path = mode_folder(config, mode) / "observations.json"
    if not path.is_file():
        raise ValueError("Run a completed strict scan on this network first")
    with path.open("rb") as stream:
        content = stream.read(64 * 1024 * 1024 + 1)
    if len(content) > 64 * 1024 * 1024:
        raise ValueError("Saved observations exceed the media selection read limit")
    document = json.loads(content)
    if (
        not isinstance(document, dict)
        or document.get("mode") != mode
        or not isinstance(document.get("rows"), list)
    ):
        raise ValueError("Invalid saved observations; run a fresh strict scan")
    summary = document.get("summary", {})
    if not isinstance(summary, dict) or summary.get("network", "default") != config.scan.network:
        raise ValueError("Saved observations do not match this network")
    if summary.get("provisional") or summary.get("interrupted"):
        raise ValueError("Complete the strict scan before media testing")
    from utils.recheck_state import apply_rechecks

    apply_rechecks(path.parent, document["rows"])
    results = []
    for row in document["rows"]:
        if not isinstance(row, dict):
            raise ValueError("Invalid observation row")
        if row.get("verification_profile") != "telegram_session" or row.get("last_recheck_failed"):
            continue
        proxy = {
            key: row[key]
            for key in ("server", "port", "secret", "source", "tag", "source_memberships")
            if key in row
        }
        proxy["kind"] = "webproxy" if mode == "webproxy" else "mtproto"
        if mode == "webproxy":
            proxy["protocol"] = "webproxy"
        result = deserialize_result(
            {
                "proxy": proxy,
                "samples": row.get("samples"),
                "verification_profile": "telegram_session",
                "quality_policy": row.get("strict_policy", {}),
                "ranking_policy": row.get("ranking_policy", "v1"),
                "proof_max_age_seconds": min(
                    row.get("proof_max_age_seconds", summary.get("proof_max_age_seconds", 1800)),
                    config.output.proof_max_age_minutes * 60,
                ),
                "provisional": row.get("provisional", False),
            }
        )
        if result.strict_eligible:
            results.append(result)
    return rank(score_all(results, config.scoring))


def cmd_media_test(config, *, mode="mtproto", link=None, top=5, budget_mib=100, minutes=10):
    from media_test.models import MediaInputError, MediaSettings, MediaSetupError, media_python_command
    from media_test.report import write_report
    from media_test.runner import public_post, run_media_test
    from scan import mode_folder
    from utils.process_lock import OutputRootLock

    if mode not in ("mtproto", "telegram", "webproxy"):
        raise MediaInputError("Media needs --mode mtproto, telegram or webproxy.")
    if not 1 <= top <= 5:
        raise MediaInputError("Choose --top from 1 to 5.")
    if not 1 <= budget_mib <= 100:
        raise MediaInputError("Choose --budget-mib from 1 to 100.")
    if not 1 <= minutes * 60 <= 600:
        raise MediaInputError("Set --minutes between 1 second and 10 minutes.")
    settings = MediaSettings(
        max_candidates=top, budget_bytes=budget_mib * 1024 * 1024, timeout_seconds=minutes * 60
    )
    if link is not None:
        link = public_post(link)
    with OutputRootLock(config.output.folder, operation="media-test"):
        try:
            candidates = _media_candidates(config, mode)
        except (ValueError, KeyError, TypeError, OSError):
            candidates = []
        if not candidates:
            raise MediaInputError(
                "No fresh qualified result from a complete scan. Resume the saved scan or run "
                f"{media_python_command()} launcher.py best10 --mode {mode} --network {config.scan.network} --count 30"
            )
        if link is None:
            link = public_post(None)
        document = run_media_test(
            candidates, network_profile=config.scan.network, message_link=link, settings=settings
        )
        # Let the user secure the session even if local storage fails.
        if document.get("logout_status") == "not_confirmed":
            _message("Logout unconfirmed. Check Telegram Settings > Devices and end the test session.")
        try:
            path = mode_folder(config, mode) / "media-report.json"
            write_report(path, document)
        except OSError:
            raise MediaSetupError(
                "Could not save the media report. Check free space and write access."
            ) from None
    print(json.dumps(document, ensure_ascii=False, indent=2))
    _message(f"Independent media report: {path}")
    return document


def _media_command(config, **options) -> int:
    """Common menu/CLI handling. Do not send RPC or credential errors to the logger."""
    from media_test.models import MediaInputError, MediaSetupError
    from utils.process_lock import OutputRootBusy

    try:
        report = cmd_media_test(config, **options)
    except (MediaInputError, MediaSetupError) as exc:
        _message(str(exc))
        return 1
    except OutputRootBusy:
        _message("Another scan or update is active. Wait for it to finish before the media test.")
        return 1
    except (KeyboardInterrupt, EOFError):
        _message("Media test cancelled.")
        return 130
    except Exception:
        _message("Media test did not finish. Check the connection and local storage, then retry.")
        return 1
    status = report.get("status")
    if status == "cancelled":
        return 130
    if status == "complete" and report.get("ranked_candidate_ids"):
        return 0
    hints = {
        "authentication_failed": "Login did not finish. Check the selected connection and Telegram login details.",
        "file_unavailable": "Choose a public post with an available document.",
        "expired_evidence": "Run a complete fresh scan on the same network.",
        "account_limited": "Telegram limited this session. Wait before retrying.",
        "budget_limit": "The data limit was reached. Try fewer candidates.",
        "time_limit": "The time limit was reached. Try fewer candidates.",
    }
    _message(hints.get(status, "Media measurements were incomplete. Check the individual results."))
    return 1


def cmd_scheduler(config: AppConfig, *, mode: str = "mtproto", limit: int | None = None):
    from scheduler.scheduler import Scheduler

    def scheduled_scan():
        if cmd_best10(config, mode=mode, limit=limit) is False:
            raise KeyboardInterrupt

    Scheduler(config, pipeline_fn=scheduled_scan).start()


def cmd_top(config: AppConfig, n: int, *, mode: str = "mtproto"):
    from scan import mode_folder
    from utils.evidence import saved_evidence_status

    path = mode_folder(config, mode) / "proxy.json"
    if not path.exists() and mode == "mtproto" and config.scan.network == "default":
        path = Path(config.output.folder) / "proxy.json"  # v2 migration, MTProto only
    if not path.exists():
        print("No exported data yet. Run: python main.py export")
        return
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeError) as exc:
        raise ValueError(f"Unreadable export: {path}. Run `python main.py export` to regenerate it.") from exc
    if not isinstance(data, list):
        raise ValueError(f"Invalid export format: {path}. Expected a JSON list.")
    if not data:
        print("The last export contains no verified proxies.")
        return
    from utils.recheck_state import apply_rechecks

    apply_rechecks(path.parent, data)
    if any(isinstance(row, dict) and row.get("last_recheck_failed") for row in data):
        _message("Omitting failed rechecks. Run recheck to test the saved list again.")
    qualified = []
    for index, proxy in enumerate(data, 1):
        if not isinstance(proxy, dict) or not isinstance(proxy.get("server"), str):
            raise ValueError(f"Invalid proxy entry {index} in {path}; regenerate the export.")
        if proxy.get("last_recheck_failed"):
            continue
        score = proxy.get("score")
        port = proxy.get("port")
        if isinstance(score, bool) or not isinstance(score, (int, float)) or not math.isfinite(score):
            raise ValueError(f"Invalid score in export entry {index}; regenerate the export.")
        if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
            raise ValueError(f"Invalid port in export entry {index}; regenerate the export.")
        if saved_evidence_status(proxy, max_age_seconds=config.output.proof_max_age_minutes * 60) != "fresh":
            continue
        if mode != "web":
            # Use the same structural proof validation as the dashboard so an
            # old saved transport probe cannot become a strict recommendation.
            from dashboard.data import _strict_qualified

            if not _strict_qualified(proxy):
                continue
        qualified.append(proxy)
    if len(qualified) != len(data):
        evidence = "fresh qualifying web evidence" if mode == "web" else "fresh strict Telegram evidence"
        _message(
            f"Skipped {len(data) - len(qualified)} saved entries without {evidence}. "
            f"Run: python main.py best10 --mode {mode} --count ALL"
        )
    if any(row.get("provisional") for row in qualified[:n]):
        _message("PROVISIONAL results from a stopped scan. Resume before relying on them.")
    for index, proxy in enumerate(qualified[:n], 1):
        port, score = proxy["port"], proxy["score"]
        latency = proxy.get("telegram_p95_ms") if mode != "web" else proxy.get("avg_latency_ms")
        metric = "Telegram RTT p95" if mode != "web" else "probe latency"
        print(f"{index:>3}. {proxy['server']}:{port} score={score:.3f} {metric}={latency} ms")
        if proxy.get("recheck_p95_ms") is not None:
            label = "SLOWER" if proxy["recheck_high_latency"] else "Latest"
            print(f"   {label} recheck p95 {proxy['recheck_p95_ms']:.0f} ms")
        if mode == "telegram":
            from tester.secrets import decode_secret, normalize_server
            from utils.models import Proxy

            try:
                saved = Proxy(
                    normalize_server(proxy["server"]), port, decode_secret(proxy.get("secret")).encoded
                )
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Invalid Telegram proxy in entry {index}; regenerate the export.") from exc
            print(saved.web_link())
    telegram_share.remember(config, mode, path.parent, qualified[:n])


def cmd_json(config: AppConfig, *, mode: str = "mtproto", limit: int | None = None):
    from scan import mode_folder

    cmd_best10(config, mode=mode, limit=limit)
    print(str(mode_folder(config, mode) / "proxy.json"))


def cmd_csv(config: AppConfig, *, mode: str = "mtproto", limit: int | None = None):
    from scan import mode_folder

    cmd_best10(config, mode=mode, limit=limit)
    print(str(mode_folder(config, mode) / "proxy.csv"))


def cmd_history(config: AppConfig, n: int = 20, *, mode: str = "mtproto"):
    from utils.scan_state import HistoryStore

    rows = HistoryStore(Path(config.output.folder) / ".state", config.scan.network, mode).rows(limit=n)
    print(f"\nHISTORY | network={config.scan.network} | mode={mode}")
    if not rows:
        _message("No saved history for this network. Run a scan first.")
    for row in rows:
        _message(json.dumps(row, ensure_ascii=False, sort_keys=True))
    _message("History is past evidence. Run a fresh scan before choosing a connection.")


def _network_name(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", value):
        raise argparse.ArgumentTypeError("Network name: 1-32 letters, digits, underscores or hyphens")
    from config.loader import ScanConfig

    try:
        return ScanConfig(network=value).validate().network
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc


def _menu_mode(*, telegram_only=False) -> str | None:
    options = {"1": "mtproto", "2": "telegram", "4": "webproxy"}
    print("J) Connect     W) Monitor")
    print("1) MTProto    2) t.me/proxy")
    if not telegram_only:
        options["3"] = "web"
        print("3) HTTP / SOCKS")
    print("4) Telegram WEB    0) Back")
    value = input("Mode: ").strip()
    if value == "0":
        return None
    if value not in options:
        raise ValueError("Choose one of the displayed modes or 0 to return")
    return options[value]


def _error(exc: Exception, config: AppConfig | None = None):
    logging.getLogger("mtselector").debug("Command failed", exc_info=True)
    _message(f"Error: {exc}")
    if isinstance(exc, ImportError):
        _message("Install the runtime packages: python -m pip install -r requirements-lite.txt")
    if config:
        _message(f"Config: {config._path or CONFIG_PATH}")


def choose_count(mode: str):
    print(f"\n[{mode.upper()}] TEST SCOPE")
    print("1) ALL - test every collected candidate")
    print("2) Custom count - test N candidates")
    print("0) Back")
    while True:
        choice = input("Choose (0-2): ").strip().lower()
        if choice in ("1", "all"):
            return None
        if choice == "0":
            return "back"
        if choice == "2":
            while True:
                value = input("Candidate count (positive integer, 0 = back): ").strip()
                if value == "0":
                    return "back"
                try:
                    return _positive_int(value)
                except argparse.ArgumentTypeError:
                    print("Enter a positive integer.")
        print("Invalid choice. Type 0, 1 (ALL), or 2.")


def _show_home(config):
    scan = config.scan
    minutes = f"{scan.time_budget_seconds / 60:g} min" if scan.time_budget_seconds else "no timer"
    data = f"{scan.data_budget_bytes / 1048576:g} MiB" if scan.data_budget_bytes else "no data cap"
    print(f"Network: {scan.network}")
    print(f"Limits: {minutes} / {data}")
    quick_seconds = min(scan.time_budget_seconds or 120, 120)
    quick_bytes = min(scan.data_budget_bytes or 8 * 1048576, 8 * 1048576)
    print(f"S) Quick MTProto  {quick_seconds:g}s / {quick_bytes / 1048576:g} MiB")
    print("J) Connect     W) Monitor")
    print("1) MTProto    2) t.me/proxy")
    print("3) HTTP/SOCKS  11) Telegram WEB")
    print("4) Dashboard   7) Resume")
    print("8) Network    18) Recheck")
    print("L) Latest  M) More  6) Exit")


def _quick_scan(config):
    # A preset is per invocation. Never raise a stricter user-defined limit.
    prepared = copy(config)
    prepared.scan = replace(
        config.scan,
        resume=False,
        time_budget_seconds=min(config.scan.time_budget_seconds or 120, 120),
        data_budget_bytes=min(config.scan.data_budget_bytes or 8 * 1048576, 8 * 1048576),
    )
    return cmd_best10(prepared, mode="mtproto", limit=30)


def _more_options():
    print(" 5) Collect      9) History")
    print("10) Retest list 12) Add WEB link")
    print("13) Time limit  14) Diagnostics")
    print("15) Sources     16) Media test")
    print("17) Save settings")
    print("19) Compare     20) Data limit")
    print("21) Move queue   T) Template")
    print("F) Feedback    X) Insights")
    print(" 0) Back")
    return input("Option: ").strip().lower()


def interactive_menu(config: AppConfig, *, open_browser: bool = True):
    print_banner()
    while True:
        _show_home(config)
        try:
            choice = input("Choose (1-21): ").strip().lower()
            if choice in ("m", "more", "?"):
                choice = _more_options()
                if choice == "0":
                    continue
        except EOFError:
            _message("No keyboard input. Run a direct command, e.g. python main.py best10")
            return
        except KeyboardInterrupt:
            print("\nBye!")
            return
        try:
            telegram_share.begin(config)
            if choice in ("j", "connect"):
                from utils.connect import interact

                interact(config, open_browser=open_browser)
            elif choice in ("w", "monitor"):
                from utils.connect import monitor

                interval = _positive_int(input("Interval 5/15/30/60 minutes [15]: ").strip() or "15")
                rounds = _positive_int(input("Rounds 1-25 [3]: ").strip() or "3")
                alert = input("Terminal bell on quality loss? [y/N]: ").lower().strip() == "y"
                monitor(config, interval=interval, rounds=rounds, alert=alert)
            elif choice == "t":
                telegram_share.configure(config)
            elif choice == "f":
                from dashboard.data import snapshot
                from scan import network_folder
                from utils.experience import OUTCOMES, record_current

                mode = _menu_mode(telegram_only=True)
                if not mode:
                    continue
                view = snapshot(network_folder(config), mode)
                for row in view["rows"][:10]:
                    print(f"{row['rank']}. {row['server']}:{row['port']}")
                rank = _positive_int(input("Result number: "))
                row = next((r for r in view["rows"][:10] if r["rank"] == rank), None)
                if not row:
                    raise ValueError("Choose a current top ten result")
                code = input("1 OK  2 Slow  3 Media slow  4 Drops  5 Failed  6 Unsure  Enter skip: ").strip()
                if code in ("1", "2", "3", "4", "5", "6"):
                    record_current(config, mode, rank, row["candidate_id"], OUTCOMES[int(code) - 1])
                    print("Feedback saved on this device.")
            elif choice == "x":
                from scan import mode_folder
                from utils.experience import report

                mode = _menu_mode(telegram_only=True)
                if mode:
                    print(json.dumps(report(mode_folder(config, mode)), indent=2))
            elif choice in ("s", "quick"):
                _quick_scan(config)
            elif choice in ("l", "latest"):
                mode = _menu_mode()
                if mode:
                    cmd_top(config, 10, mode=mode)
            elif choice in ("1", "2", "3", "11"):
                if choice == "2":
                    print("Telegram Web Link (MTProto, HTTPS)")
                mode = {"1": "mtproto", "2": "telegram", "3": "web", "11": "webproxy"}[choice]
                count = choose_count(mode)
                if count != "back":
                    cmd_best10(config, mode=mode, limit=count)
            elif choice == "4":
                cmd_dashboard(config, open_browser=open_browser)
            elif choice == "5":
                mode_choice = input(
                    "Collect: 1) MTProto  2) Telegram links  3) HTTP / SOCKS  4) Telegram WEB  0) Back: "
                ).strip()
                if mode_choice in ("1", "2", "3", "4"):
                    cmd_collect(
                        config,
                        mode={"1": "mtproto", "2": "telegram", "3": "web", "4": "webproxy"}[mode_choice],
                    )
                elif mode_choice != "0":
                    print("Invalid choice. Returning to the menu.")
            elif choice in ("6", "0"):
                print("Bye!")
                return
            elif choice == "7":
                mode = _menu_mode()
                if mode:
                    resume_choice = input("Resume: 1) Scan  2) Saved-candidate recheck  0) Back: ").strip()
                    if resume_choice == "0":
                        continue
                    if resume_choice not in ("1", "2"):
                        raise ValueError("Choose resume 1, 2, or 0 to return")
                    previous = config.scan.resume
                    try:
                        config.scan.resume = True
                        resume_command = cmd_recheck if resume_choice == "2" else cmd_best10
                        resume_command(config, mode=mode, limit=None)
                    finally:
                        config.scan.resume = previous
            elif choice == "8":
                config.scan.network = _network_name(
                    input("Network (mci, irancell, rightel, wifi or custom name): ").strip()
                )
                _message(
                    f"Selected network: {config.scan.network}. Results, checkpoints and history stay separate."
                )
            elif choice == "9":
                mode = _menu_mode()
                if mode:
                    cmd_history(config, mode=mode)
            elif choice == "10":
                mode = _menu_mode()
                if mode:
                    cmd_recheck(config, mode=mode)
            elif choice == "12":
                link = input("Telegram WEB link (0 = back): ").strip()
                if link != "0":
                    cmd_add_webproxy(config, link)
            elif choice == "13":
                duration = input("Testing minutes: 3 / 10 / 20 / custom; 0 = unlimited: ").strip()
                config.scan.time_budget_seconds = None if duration == "0" else _minutes(duration) * 60
                config.scan.validate()
                if config.scan.time_budget_seconds:
                    print(f"13) Testing time: {config.scan.time_budget_seconds / 60:g} minutes")
            elif choice == "14":
                cmd_doctor(config)
            elif choice == "15":
                from utils.user_sources import SourceStore

                for row in SourceStore(config).list():
                    _message(f"{row['id'][:12]} | {row['mode']} | {row['name']} | enabled={row['enabled']}")
                _message("Manage sources in the local dashboard or with: python main.py sources --help")
            elif choice == "16":
                mode = _menu_mode(telegram_only=True)
                if mode:
                    _media_command(config, mode=mode)
            elif choice == "17":
                from utils.settings import save_settings

                save_settings(config)
                print("17) Save settings - done")
            elif choice in ("18", "19"):
                from utils.quick_choice import compare_choices, print_choice, quick_choice

                mode = _menu_mode(telegram_only=True)
                if mode:
                    goal = (
                        input("Goal [message] / download / video / stability / balanced / lite: ")
                        .strip()
                        .lower()
                        or "message"
                    )
                    action = quick_choice if choice == "18" else compare_choices
                    result = action(config, mode=mode, goal=goal)
                    if print_choice(result) and choice == "18":
                        telegram_share.remember_choices(config, mode, result)
            elif choice == "20":
                size = input("Application data budget in MiB per scan (0 = unlimited): ").strip()
                allowance = None if size == "0" else _positive_int(size) * 1048576
                config.scan = replace(config.scan, data_budget_bytes=allowance).validate()
            elif choice == "21":
                mode = _menu_mode()
                if mode:
                    transfer_pool(config, input("Source network: ").strip(), mode=mode)
            else:
                print("Invalid choice. Type a number from 1 to 21.")
            telegram_share.offer(config)
        except KeyboardInterrupt:
            print("\nCancelled. Returning to the menu.")
        except EOFError:
            _message("No keyboard input. Use a direct command with --mode and --count.")
            return
        except Exception as exc:
            _error(exc, config)


def _positive_int(value: str) -> int:
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("N must be a positive integer") from exc
    if number <= 0:
        raise argparse.ArgumentTypeError("N must be a positive integer")
    return number


def _candidate_count(value: str) -> int | None:
    return None if value.casefold() == "all" else _positive_int(value)


def _minutes(value: str) -> float:
    try:
        minutes = float(value)
        if not math.isfinite(minutes) or not 0.01 <= minutes <= 1440:
            raise ValueError
        return minutes
    except (ValueError, TypeError) as exc:
        raise argparse.ArgumentTypeError("Minutes must be a finite number between 0.01 and 1440") from exc


def _activate_managed_runtime(argv):
    from utils.updater import UpdateError, _read, runtime_python

    if (PROJECT_ROOT / ".revmamad" / "updates" / "windows-pending.json").is_file():
        raise UpdateError(
            "Windows ZIP update interrupted. Run update --rollback or repeat install.ps1 with the verified ZIP."
        )
    pending = _read(PROJECT_ROOT / ".revmamad" / "updates" / "last.json")
    if pending and pending.get("phase") == "prepared":
        raise UpdateError("An update was interrupted. Run: python main.py update --rollback")
    active_python = runtime_python(PROJECT_ROOT, _read(PROJECT_ROOT / ".revmamad" / "active-runtime.json"))
    if active_python and active_python.resolve() != Path(sys.executable).resolve():
        os.execv(str(active_python), [str(active_python), str(Path(__file__).resolve()), *argv])


def main(argv: list[str] | None = None, *, managed_runtime: bool = False) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] in ("calibration", "field"):
        try:
            if managed_runtime:
                _activate_managed_runtime(argv)
            if argv[0] == "field":
                from benchmark.field import cli

                return cli(argv[1:])
            from benchmark.calibration import main as calibration_main

            return calibration_main(argv[1:])
        except Exception as exc:
            _error(exc)
            return 1
    parser = argparse.ArgumentParser(description=__doc__, epilog="No command opens the interactive menu.")
    parser.add_argument(
        "command",
        nargs="?",
        default="menu",
        choices=(
            "menu",
            "run",
            "best10",
            "collect",
            "benchmark",
            "export",
            "dashboard",
            "scheduler",
            "top",
            "json",
            "csv",
            "history",
            "selftest",
            "recheck",
            "quick-open",
            "connect",
            "monitor",
            "insights",
            "compare",
            "field",
            "add-webproxy",
            "doctor",
            "sources",
            "media-test",
            "update",
            "settings",
        ),
    )
    parser.add_argument(
        "n", nargs="?", type=_positive_int, help="number of proxies to show with 'top' (default: 10)"
    )
    parser.add_argument(
        "--config", type=Path, help="custom YAML config (its relative paths use its containing directory)"
    )
    parser.add_argument(
        "--no-browser", action="store_true", help="show the dashboard URL without opening a browser"
    )
    parser.add_argument("--version", action="version", version=f"REVMAMAD {__version__}")
    parser.add_argument(
        "--mode",
        choices=("mtproto", "telegram", "web", "webproxy"),
        default="mtproto",
        help="mtproto=MTProxy; telegram=t.me/proxy share links; web=HTTP/SOCKS; webproxy=Telegram WEB",
    )
    parser.add_argument(
        "--count",
        type=_candidate_count,
        default=None,
        metavar="ALL|N",
        help="candidates to test, not the top10 result count (default: ALL)",
    )
    parser.add_argument(
        "--network", type=_network_name, help="named local network profile, e.g. wifi or mobile"
    )
    parser.add_argument("--resume", action="store_true", help="continue a recent matching checkpoint")
    parser.add_argument("--minutes", type=_minutes, help="time budget, e.g. 3, 10 or 20 minutes")
    parser.add_argument("--fixed-workers", action="store_true", help="disable adaptive concurrency")
    parser.add_argument("--data-mib", type=_positive_int, help="application data budget per scan in MiB")
    parser.add_argument(
        "--from-network", type=_network_name, help="retest a stopped candidate pool on --network"
    )
    from utils.goals import GOALS

    parser.add_argument("--goal", choices=GOALS, help="connect, quick-open or compare goal")
    parser.add_argument(
        "--interval", type=int, choices=(5, 15, 30, 60), help="foreground monitor interval in minutes"
    )
    parser.add_argument("--rounds", type=_positive_int, help="monitor rounds, 1 to 25")
    parser.add_argument("--alert", action="store_true", help="sound the terminal bell if quality drops")
    parser.add_argument("--candidate-id", action="append", help="display ID to compare (up to three)")
    parser.add_argument("--open", action="store_true", help="open the first freshly rechecked Telegram link")
    parser.add_argument("--read-only", action="store_true", help="disable local dashboard scan controls")
    parser.add_argument(
        "--link",
        help="WEB link for add-webproxy, or public file post for media-test (omit to enter privately)",
    )
    parser.add_argument("--data-dir", type=Path, help="explicit personal sources/settings directory")
    parser.add_argument("--report", type=Path, help="redacted doctor report destination")
    parser.add_argument(
        "--action",
        default="list",
        choices=("list", "add", "manual", "import", "export", "enable", "disable", "save"),
    )
    parser.add_argument("--file", type=Path, help="personal sources file or local ZIP for update")
    parser.add_argument("--sha256", help="expected SHA-256 for a local update --file")
    parser.add_argument("--source-id", help="source digest from sources --action list")
    parser.add_argument("--url", help="public source URL")
    parser.add_argument("--name", help="personal source name")
    parser.add_argument(
        "--source-type",
        default="http_txt",
        choices=("http_txt", "http_json", "json_feed", "github_raw", "telegram_channel"),
    )
    parser.add_argument("--protocol", default="http", choices=("http", "https", "socks4", "socks5"))
    parser.add_argument("--top", type=_positive_int, default=5, help="media candidates, 1-5")
    parser.add_argument(
        "--budget-mib", type=_positive_int, default=100, help="media observed byte budget, 1-100 MiB"
    )
    parser.add_argument(
        "--ranking-policy", choices=("v1", "v2-experimental"), help="v2 requires calibration before promotion"
    )
    parser.add_argument(
        "--rollback", action="store_true", help="restore the previous validated application update"
    )
    parser.add_argument("--check", action="store_true", help="check for an update without applying it")
    parser.add_argument("--ref", help="explicit branch/tag for an update")
    parser.add_argument(
        "--single-stage", action="store_true", help="strict baseline scan without sustained finalists"
    )
    parser.add_argument(
        "--no-prefilter", action="store_true", help="apply full strict tests to every selected candidate"
    )
    args = parser.parse_args(argv)
    if args.sha256 is not None or (args.file is not None and args.command == "update"):
        if (
            args.command != "update"
            or args.file is None
            or args.rollback
            or args.ref is not None
            or not re.fullmatch(r"[a-fA-F0-9]{64}", args.sha256 or "")
        ):
            parser.error("Use update --file ZIP --sha256 HASH with an optional --check only")
    if args.command == "field":
        parser.error("Use field as the first argument, e.g. field --help")
    if args.from_network and (args.command != "best10" or args.resume or not args.network):
        parser.error("--from-network requires best10 with an explicit destination --network and no --resume")
    if args.command != "monitor" and (args.interval or args.rounds or args.alert):
        parser.error("--interval, --rounds and --alert require monitor")
    if (args.open and args.command not in ("quick-open", "connect")) or (
        args.candidate_id and args.command != "compare"
    ):
        parser.error("--open requires quick-open or connect and --candidate-id requires compare")
    if args.goal and args.command not in ("quick-open", "compare", "connect"):
        parser.error("--goal requires quick-open, connect or compare")
    if args.data_mib and args.command not in (
        "best10",
        "run",
        "benchmark",
        "dashboard",
        "compare",
        "quick-open",
        "connect",
        "monitor",
        "export",
        "json",
        "csv",
        "recheck",
        "scheduler",
        "menu",
    ):
        parser.error("--data-mib requires a scan command")
    if args.n is not None and args.command not in ("top", "history"):
        parser.error("N is only supported with the 'top' and 'history' commands")
    if args.resume and args.command not in ("menu", "run", "best10", "export", "json", "csv", "recheck"):
        parser.error("--resume requires a saved scan command (best10, run, export, json, csv, or menu)")
    config = None
    try:
        if managed_runtime and args.command != "update":
            _activate_managed_runtime(argv)
        personal_config = args.data_dir.expanduser().resolve() / "settings.yaml" if args.data_dir else None
        config = load_config(
            args.config
            or (
                personal_config
                if personal_config and personal_config.is_file()
                else CONFIG_PATH if args.data_dir else None
            )
        )
        if (
            args.config is None
            and (personal_config or PROJECT_ROOT / ".revmamad/user-data/settings.yaml").is_file()
        ):
            from utils.settings import refresh_alpha_catalog

            refresh_alpha_catalog(config)
        config._external_config = args.config is not None and args.config.resolve() != CONFIG_PATH.resolve()
        if args.data_dir:
            config._user_data_dir = args.data_dir.expanduser().resolve()
        if args.ranking_policy:
            config.scoring.policy = args.ranking_policy
        if args.network is not None:
            config.scan.network = args.network
        if args.data_mib:
            config.scan.data_budget_bytes = args.data_mib * 1048576
            config.scan.validate()
        if args.resume:
            config.scan.resume = True
        if args.minutes is not None:
            config.scan.time_budget_seconds = args.minutes * 60
        if args.fixed_workers:
            config.scan.adaptive_workers = False
        config._dashboard_read_only = args.read_only
        if args.single_stage:
            config.scan.strategy = "single"
        if args.no_prefilter:
            config.scan.prefilter = False
        if args.command != "media-test":
            setup_logger(
                name="mtselector",
                log_dir=config.logging.log_dir,
                level=getattr(logging, config.logging.level),
            )
        if args.command in (
            "best10",
            "run",
            "benchmark",
            "top",
            "recheck",
            "export",
            "quick-open",
            "connect",
        ):
            telegram_share.begin(config)
        if args.command == "menu":
            interactive_menu(config, open_browser=not args.no_browser)
        elif args.from_network:
            transfer_pool(config, args.from_network, mode=args.mode, limit=args.count)
        elif args.command == "insights":
            from scan import mode_folder
            from utils.experience import report

            print(json.dumps(report(mode_folder(config, args.mode)), indent=2))
        elif args.command == "monitor":
            from utils.connect import monitor

            return (
                0
                if monitor(
                    config,
                    mode=args.mode,
                    interval=args.interval or 15,
                    rounds=args.rounds or 3,
                    alert=args.alert,
                )
                else 1
            )
        elif args.command in ("quick-open", "compare", "connect"):
            from utils.quick_choice import compare_choices, print_choice, quick_choice

            if args.command == "connect":
                from utils.connect import connect

                result = connect(config, mode=args.mode, goal=args.goal or "message")
            elif args.command == "quick-open":
                result = quick_choice(config, mode=args.mode, goal=args.goal or "message")
            else:
                result = compare_choices(
                    config, mode=args.mode, goal=args.goal or "message", candidate_ids=args.candidate_id
                )
            shown = print_choice(result, open_first=args.open)
            if shown and not args.open:
                telegram_share.remember_choices(config, args.mode, result)
                telegram_share.offer(config)
            return 0 if shown else 1
        elif args.command == "run":
            if args.mode == "mtproto" and args.count is None:
                from exporter.exporter import eligible_results

                _show_best(
                    config, eligible_results(run_pipeline(config, export=True), config.output), "mtproto"
                )
            else:
                cmd_best10(config, mode=args.mode, limit=args.count)
        elif args.command == "dashboard":
            cmd_dashboard(config, open_browser=not args.no_browser)
        elif args.command == "top":
            if args.mode == "mtproto":
                cmd_top(config, args.n or 10)
            else:
                cmd_top(config, args.n or 10, mode=args.mode)
        elif args.command == "history":
            cmd_history(config, args.n or 20, mode=args.mode)
        elif args.command == "selftest":
            from utils.selftest import run_selftest

            return run_selftest(config)
        elif args.command == "add-webproxy":
            cmd_add_webproxy(config, args.link)
        elif args.command == "doctor":
            return cmd_doctor(config, report=args.report)
        elif args.command == "sources":
            cmd_sources(config, args)
        elif args.command == "media-test":
            return _media_command(
                config,
                mode=args.mode,
                link=args.link,
                top=args.top,
                budget_mib=args.budget_mib,
                minutes=args.minutes or 10,
            )
        elif args.command == "settings":
            from utils.settings import save_settings

            if args.action != "save":
                raise ValueError(
                    "Use settings --action save to preserve the current configuration in user-data"
                )
            print(save_settings(config))
        elif args.command == "update":
            from utils.updater import update

            print(
                json.dumps(
                    update(
                        PROJECT_ROOT,
                        rollback=args.rollback,
                        check=args.check,
                        ref=args.ref,
                        output_folder=config.output.folder,
                        **({"archive": args.file, "sha256": args.sha256} if args.file is not None else {}),
                    ),
                    indent=2,
                )
            )
        else:
            commands = {
                "best10": cmd_best10,
                "collect": cmd_collect,
                "benchmark": cmd_benchmark,
                "export": cmd_export,
                "scheduler": cmd_scheduler,
                "json": cmd_json,
                "csv": cmd_csv,
                "recheck": cmd_recheck,
            }
            if args.mode == "mtproto" and args.count is None:
                commands[args.command](config)
            else:
                commands[args.command](config, mode=args.mode, limit=args.count)
        if args.command != "menu":
            telegram_share.offer(config)
    except KeyboardInterrupt:
        print("\nCancelled.")
        return 130
    except Exception as exc:
        _error(exc, config)
        return 1
    return 0


if __name__ == "__main__":
    # Parse the command before runtime selection so recovery also works when
    # global options precede `update`. Help/version need no working runtime.
    raise SystemExit(main(managed_runtime=True))
