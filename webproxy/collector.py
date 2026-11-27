"""Bounded feed retrieval with isolated failures and stable source reports."""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import TYPE_CHECKING

from collector.budget_order import collect_groups
from collector.health import SourceHealth, quality_counts, source_identity
from collector.provenance import merge_groups
from utils.budget_http import FeedClient, UnsupportedBudgetTransport
from utils.data_budget import FeedBudgetLimit, current_budget, standalone_collection
from webproxy.models import WebProxy
from webproxy.sources import parse_json_feed, parse_text_blob

if TYPE_CHECKING:
    from config.loader import AppConfig

MAX_SOURCE_BYTES = 4 * 1024 * 1024
MAX_SOURCE_REQUESTS = 8
logger = logging.getLogger("mtselector.web.collector")


class WebCollector:
    def __init__(self, config: AppConfig):
        self.config = config
        self.source_reports: list[dict] = []
        self.health = SourceHealth(config, "web")
        self._enabled_sources = []
        self._source_by_proxy: dict[str, list[str]] = {}
        self._collection_completed = False

    @property
    def health_rows(self) -> list[dict]:
        return self.health.rows(self._enabled_sources)

    def record_quality(self, results) -> list[dict]:
        if not self._collection_completed:
            return self.source_reports
        counts = quality_counts(results, self._source_by_proxy, self._enabled_sources)
        seen = set()
        for source, report in zip(self._enabled_sources, self.source_reports):
            identity = source_identity(source)
            report.update(
                counts[identity]
                if identity not in seen
                else {"checked": 0, "qualified": 0, "strict_qualified": 0}
            )
            report["quality_attribution"] = "all_memberships_non_additive"
            seen.add(identity)
        measured = [s for s in self._enabled_sources if counts[source_identity(s)]["checked"]]
        self.health.record_quality(measured if current_budget() else self._enabled_sources, counts)
        return self.source_reports

    async def _fetch_url(self, client, url: str) -> str:
        async with client.stream("GET", url, timeout=15.0, follow_redirects=True) as response:
            response.raise_for_status()
            body = bytearray()
            async for chunk in response.aiter_bytes():
                if len(body) + len(chunk) > MAX_SOURCE_BYTES:
                    raise ValueError("Source exceeds download limit")
                body.extend(chunk)
            encoding = "utf-8-sig" if body.startswith(b"\xef\xbb\xbf") else response.encoding or "utf-8"
            return body.decode(encoding, errors="replace")

    async def _read_local_file(self, url: str) -> str:
        def read() -> str:
            with Path(url[len("file://") :]).open("rb") as handle:
                body = handle.read(MAX_SOURCE_BYTES + 1)
            if len(body) > MAX_SOURCE_BYTES:
                raise ValueError("Source exceeds download limit")
            return body.decode("utf-8-sig")

        return await asyncio.to_thread(read)

    @standalone_collection
    async def collect_async(self) -> list[WebProxy]:
        import httpx

        enabled = [s for s in self.config.web_sources if s.enabled]
        self.source_reports = []
        self._enabled_sources = []
        self._source_by_proxy = {}
        self._collection_completed = False
        semaphore = asyncio.Semaphore(MAX_SOURCE_REQUESTS)
        async with FeedClient("Revmamad/3.0 (Web proxy collector)") as client:

            async def fetch(index):
                source = enabled[index]
                cooldown = self.health.cooldown_report(source)
                if cooldown is not None:
                    return [], cooldown
                async with semaphore:
                    fetched = False
                    try:
                        text = (
                            source._manual_text
                            if hasattr(source, "_manual_text")
                            else (
                                await self._read_local_file(source.url)
                                if source.url.startswith("file://")
                                else await self._fetch_url(client, source.url)
                            )
                        )
                        fetched = True
                        parser = (
                            parse_json_feed
                            if source.type in {"http_json", "json_feed", "github_raw"}
                            else parse_text_blob
                        )
                        proxies = parser(text, source.name, source.protocol)
                        return proxies, {
                            "name": source.name,
                            "status": "ok" if proxies else "empty",
                            "count": len(proxies),
                            "fetched": True,
                        }
                    except FeedBudgetLimit:
                        return [], {"name": source.name, "count": 0, "status": "budget_partial"}
                    except UnsupportedBudgetTransport:
                        raise
                    except Exception as exc:
                        detail = type(exc).__name__
                        if isinstance(exc, httpx.HTTPStatusError):
                            detail += f" (HTTP {exc.response.status_code})"
                        logger.warning("Web source '%s' failed: %s", source.name, detail)
                        return [], {
                            "name": source.name,
                            "status": "error",
                            "count": 0,
                            "fetched": fetched,
                            "error": detail,
                            "_health_network_error": isinstance(exc, (httpx.HTTPError, OSError)),
                        }

            def skipped(index):
                return [], {"name": enabled[index].name, "count": 0, "status": "budget_skipped"}

            groups = await collect_groups(enabled, self.health, fetch, skipped)
        unique = {}
        reports = [report for _, report in groups]
        network_errors = [bool(report.pop("_health_network_error", False)) for report in reports]
        self.health.record_collection(enabled, reports, network_errors)
        unique, self._source_by_proxy = merge_groups(enabled, [group for group, _ in groups], reports)
        self.source_reports = reports
        self._enabled_sources = enabled
        self._collection_completed = True
        return list(unique.values())

    def collect(self) -> list[WebProxy]:
        controller = getattr(self.config, "_scan_controller", None)
        if controller is not None:
            return asyncio.run(
                controller.run(
                    self.collect_async, deadline=getattr(self.config, "_scan_collection_deadline", None)
                )
            )
        return asyncio.run(self.collect_async())
