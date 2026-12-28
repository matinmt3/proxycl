"""Real loopback I/O and accounting boundaries for opt-in scan budgets."""

import asyncio
import contextlib
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx
import pytest

from collector.budget_order import _indices
from collector.collector import Collector
from collector.telegram_webproxy import TelegramWebCollector
from config.loader import AppConfig, SourceConfig, WebSourceConfig
from scan import mode_folder, run_scan
from telegram_webproxy.carrier import WebProxyCarrier
from telegram_webproxy.models import TelegramWebProxy
from tester.mtproto import test_proxy_once as mt_probe
from tester.mtproto import test_proxy_strict as strict_probe
from tests.test_mtproto import KEY, TLS_SECRET, emulate_proxy
from tests.test_webproxy_protocols import protocol_fixture
from tests.test_webproxy_protocols import tls_contexts as _tls_contexts
from utils.budget_http import UnsupportedBudgetTransport, metered_client
from utils.data_budget import FeedBudgetLimit, scan_budget
from utils.models import Proxy
from utils.scan_control import ScanController, ScanStopped
from webproxy.collector import WebCollector
from webproxy.models import WebProxy
from webproxy.tester import test_proxy_once as web_probe

tls_contexts = _tls_contexts


@pytest.fixture
def feed_server():
    traffic = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            request = self.raw_requestline + self.headers.as_bytes()
            traffic.append((self.path, len(request)))
            if self.path == "/redirect":
                self.send_response(302)
                self.send_header("Location", "/small")
            else:
                self.send_response(200)
            body = b"x" * 32768 if self.path == "/big" else b""
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            with contextlib.suppress(ConnectionError):
                self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}", traffic
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


@pytest.mark.parametrize(
    "mode,cls,field",
    [
        ("mtproto", Collector, "sources"),
        ("web", WebCollector, "web_sources"),
        ("webproxy", TelegramWebCollector, "webproxy_sources"),
    ],
)
def test_partial_feed_quota_retains_last_complete_snapshot_and_source_health(
    tmp_path, feed_server, mode, cls, field
):
    url, traffic = feed_server
    config = AppConfig.load()
    config.output.folder = str(tmp_path)
    config.scan.network = "meter-test"
    config.scan.data_budget_bytes = 4096
    source_type = WebSourceConfig if mode == "web" else SourceConfig
    feeds = [source_type(path, "http_txt", url + path) for path in ("/redirect", "/big", "/never")]
    setattr(config, field, feeds)
    folder = mode_folder(config, mode)
    folder.mkdir(parents=True)
    saved = '{"previous":"complete"}'
    (folder / "completed_snapshot.json").write_text(saved)
    outcome = run_scan(config, mode)
    usage = outcome.summary["data_budget"]
    assert usage["feed_bytes"] == usage["used_bytes"] == 2048
    assert usage["probe_bytes"] == 0 and usage["feed_limited"]
    assert [p for p, _ in traffic] == ["/redirect", "/small", "/big"]
    assert [r["status"] for r in outcome.source_reports] == ["empty", "budget_partial", "budget_skipped"]
    assert not outcome.summary["collection_complete"]
    assert outcome.summary["provisional"] and outcome.summary["stop_reason"] == "feed_data_budget"
    assert (folder / "completed_snapshot.json").read_text() == saved
    assert not outcome.summary["failure_counts"]
    state = cls(config).health.rows(feeds)
    assert state[1].get("budget_attempt_at") and not state[1].get("consecutive_failures")
    assert not state[2].get("last_checked")
    assert json.loads((folder / "snapshot.json").read_text())["summary"]["data_budget"] == usage


def test_standalone_collector_respects_configured_cap_before_first_connection(tmp_path, feed_server):
    url, traffic = feed_server
    config = AppConfig.load()
    config.output.folder = str(tmp_path)
    config.scan.data_budget_bytes = 1
    config.sources = [SourceConfig("feed", "http_txt", url)]
    collector = Collector(config)
    assert collector.collect() == []
    assert collector.source_reports[0]["status"] == "budget_skipped"
    assert not traffic


@pytest.mark.asyncio
async def test_read_reservation_is_shared_and_released_on_cancellation():
    with scan_budget(20, ScanController()) as budget:
        entered = asyncio.Event()

        async def blocked(n):
            assert n == 9
            entered.set()
            await asyncio.Event().wait()

        task = asyncio.create_task(budget.read(blocked, 9, "feed"))
        await entered.wait()
        with pytest.raises(FeedBudgetLimit):
            budget.charge_write(2, "feed")
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        budget.charge_write(10, "feed")
        budget.charge_write(10, "probe")
        with pytest.raises(ScanStopped):
            budget.charge_write(1, "probe")
        assert budget.summary()["used_bytes"] == 20


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["http", "https", "socks4", "socks5"])
async def test_metered_web_round_trip_and_stop_before_oversized_write(tls_contexts, kind):
    async with protocol_fixture(kind, tls_contexts, fragment=True) as peer:
        proxy = WebProxy("localhost", peer["proxy_port"], kind)
        args = {"target_url": peer["target"], "ssl_context": peer["client_context"]}
        with scan_budget(65536, ScanController()) as budget:
            sample = await web_probe(proxy, **args)
            assert sample.success
            assert len(peer["requests"][0]) < budget.summary()["probe_bytes"] < 2048
        with scan_budget(1, ScanController()) as budget:
            with pytest.raises(ScanStopped):
                await web_probe(proxy, **args)
            assert budget.summary()["used_bytes"] == 0
        assert len(peer["requests"]) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("secret", [KEY.hex(), "dd" + KEY.hex(), TLS_SECRET])
async def test_metered_mtproto_res_pq_exchange(secret):
    errors, tasks = [], []

    def handle(reader, writer):
        tasks.append(asyncio.create_task(emulate_proxy(reader, writer, secret, "valid", errors)))

    server = await asyncio.start_server(handle, "127.0.0.1", 0)
    async with server:
        proxy = Proxy("127.0.0.1", server.sockets[0].getsockname()[1], secret)
        with scan_budget(65536, ScanController()) as budget:
            assert (await mt_probe(proxy, 2, 2)).success
            assert 100 < budget.summary()["probe_bytes"] < 65536
    await asyncio.gather(*tasks)
    assert not errors


@pytest.mark.asyncio
async def test_web_relay_http_request_honors_probe_cap(feed_server):
    url, traffic = feed_server
    with scan_budget(512, ScanController()) as budget:
        carrier = WebProxyCarrier(TelegramWebProxy("relay.example.com", KEY.hex()))
        try:
            with pytest.raises(ScanStopped):
                await carrier._request("GET", url + "/big")
            assert budget.summary()["probe_bytes"] == 512
            assert budget.summary()["feed_bytes"] == 0
            assert [p for p, _ in traffic] == ["/big"]
        finally:
            await carrier.client.aclose()


@pytest.mark.asyncio
async def test_unsupported_transport_rejected_before_request():
    calls = []
    async with httpx.AsyncClient(transport=httpx.MockTransport(calls.append)) as client:
        with scan_budget(1000, ScanController()), pytest.raises(ValueError, match="bounded scan"):
            metered_client(client, "probe")
    assert not calls


def test_metered_scheduling_keeps_exploration_and_qualified_yield():
    urls = [SourceConfig(str(i), "http_txt", "http://example.test/" + str(i)) for i in range(6)]
    rows = [
        {"last_checked": 5},
        {"qualified": 3, "checked": 4, "last_checked": 9},
        {"last_checked": 7},
        {"qualified": 2, "checked": 4, "last_checked": 8},
        {"last_checked": 1},
        {"last_checked": 2},
    ]
    order = list(_indices(urls, rows))
    assert order[:3] == [4, 1, 3]
    assert sorted(order) == list(range(6))


@pytest.mark.parametrize("strategy", ["single", "staged"])
def test_probe_budget_stop_preserves_pool_without_fabricating_failure(tmp_path, feed_server, strategy):
    from urllib.parse import urlsplit

    config = AppConfig.load()
    config.output.folder = str(tmp_path)
    config.scan.strategy = strategy
    config.scan.data_budget_bytes = 1
    url, traffic = feed_server
    config._favourite_proxies = [Proxy("127.0.0.1", urlsplit(url).port, KEY.hex())]
    result = run_scan(config, "mtproto")
    assert result.summary["provisional"]
    assert result.summary["stop_reason"] == "data_budget"
    assert result.summary["data_budget"]["probe_limited"]
    assert result.summary["data_budget"]["used_bytes"] == 0
    assert not result.summary["failure_counts"]
    assert not result.top and not traffic
    config.scan.resume = True
    resumed = run_scan(config, "mtproto")
    assert resumed.summary["run_id"] == result.summary["run_id"]
    assert resumed.summary["resumed"] and resumed.summary["selected"] == 1
    assert resumed.summary["stop_reason"] == "data_budget"


@pytest.mark.asyncio
@pytest.mark.parametrize("probe", [mt_probe, strict_probe])
async def test_local_http_stack_limit_is_not_a_failed_telegram_web_candidate(monkeypatch, probe):
    async def unsupported(*args, **kwargs):
        raise UnsupportedBudgetTransport("Installed HTTP transport does not support a bounded scan")

    monkeypatch.setattr("telegram_webproxy.carrier.open_connection", unsupported)
    with pytest.raises(UnsupportedBudgetTransport):
        await probe(TelegramWebProxy("relay.example.com", KEY.hex()))


@pytest.mark.asyncio
async def test_httpx_029_metered_redirect_and_body_are_bounded(monkeypatch, feed_server):
    # The Windows lite installer resolves HTTPX 0.29 even on older developer machines.
    monkeypatch.setattr(httpx, "__version__", "0.29.0")
    url, traffic = feed_server
    async with httpx.AsyncClient(follow_redirects=True, trust_env=False) as client:
        with scan_budget(2048, ScanController()) as budget:
            metered_client(client, "feed")
            assert (await client.get(url + "/redirect")).status_code == 200
            assert 0 < budget.summary()["feed_bytes"] < 1024
            with pytest.raises(FeedBudgetLimit):
                await client.get(url + "/big")
            assert budget.summary()["feed_bytes"] == 1024
            assert budget.summary()["probe_bytes"] == 0
    assert [path for path, _ in traffic] == ["/redirect", "/small", "/big"]


@pytest.mark.asyncio
async def test_unverified_httpx_version_never_silently_disables_metering(monkeypatch):
    monkeypatch.setattr(httpx, "__version__", "0.30.0")
    async with httpx.AsyncClient(trust_env=False) as client:
        with scan_budget(2048, ScanController()), pytest.raises(UnsupportedBudgetTransport):
            metered_client(client, "feed")
