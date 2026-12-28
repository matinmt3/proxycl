"""Meter each HTTPX connection below headers, content decoding and redirects.

HTTPX has no public hook at this layer. Only instrument known, unused native
HTTPX/HTTPCore pools and abort if an installed version changes their contract.
Normal scans use HTTPX's original client without touching its internals.
"""

from utils.data_budget import current_budget


class UnsupportedBudgetTransport(ValueError):
    """The installed HTTP stack cannot enforce the requested cap."""


class FeedClient:
    """Share one lazy HTTP client across feeds in the same collection.

    Local sources, skipped feeds and cancelled work do not need TLS trust
    stores. Constructing the HTTPX pools eagerly would block the event loop
    during their initialization even for those paths.
    """

    def __init__(self, user_agent):
        self.user_agent = user_agent
        self.client = None

    def stream(self, *args, **kwargs):
        if self.client is None:
            import httpx

            client = httpx.AsyncClient(headers={"User-Agent": self.user_agent})
            self.client = metered_client(client, "feed")
        return self.client.stream(*args, **kwargs)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        if self.client is not None:
            await self.client.aclose()


class _Stream:
    def __init__(self, stream, budget, group):
        self.stream, self.budget, self.group = stream, budget, group

    async def read(self, max_bytes, timeout=None):
        return await self.budget.read(lambda n: self.stream.read(n, timeout), max_bytes, self.group)

    async def write(self, buffer, timeout=None):
        self.budget.charge_write(len(buffer), self.group)
        await self.stream.write(buffer, timeout)

    async def start_tls(self, ssl_context, server_hostname=None, timeout=None):
        self.budget.check(self.group)
        upgraded = await self.stream.start_tls(ssl_context, server_hostname, timeout)
        return _Stream(upgraded, self.budget, self.group)

    def get_extra_info(self, info):
        return self.stream.get_extra_info(info)

    async def aclose(self):
        await self.stream.aclose()


class _Backend:
    def __init__(self, backend, budget, group):
        self.backend, self.budget, self.group = backend, budget, group

    async def connect_tcp(self, *args, **kwargs):
        self.budget.check(self.group)
        connection = await self.backend.connect_tcp(*args, **kwargs)
        return _Stream(connection, self.budget, self.group)

    async def connect_unix_socket(self, *args, **kwargs):
        self.budget.check(self.group)
        connection = await self.backend.connect_unix_socket(*args, **kwargs)
        return _Stream(connection, self.budget, self.group)

    async def sleep(self, seconds):
        await self.backend.sleep(seconds)


def check_metered_http():
    """Validate the actual quick-scan HTTP stack without making a network request."""
    import asyncio

    import httpx

    from utils.data_budget import scan_budget
    from utils.scan_control import ScanController

    async def check():
        async with httpx.AsyncClient() as client:
            with scan_budget(2048, ScanController()):
                metered_client(client, "feed")

    asyncio.run(check())


def metered_client(client, group):
    budget = current_budget()
    if budget is None:
        return client
    import httpcore
    import httpx

    error = (
        "Installed HTTP transport does not support a bounded scan. "
        "Check HTTPX 0.27-0.29, HTTPCore 1.x and the configured proxy transport. "
        "No unmetered fallback was used."
    )
    native_pools = (httpcore.AsyncConnectionPool, httpcore.AsyncHTTPProxy)
    if httpcore.__version__.split(".")[0] != "1" or httpx.__version__.split(".")[:2] not in (
        ["0", "27"],
        ["0", "28"],
        ["0", "29"],
    ):
        raise UnsupportedBudgetTransport(error)
    if not isinstance(getattr(client, "_mounts", None), dict):
        raise UnsupportedBudgetTransport(error)
    transports = {getattr(client, "_transport", None), *(t for t in client._mounts.values() if t is not None)}
    for transport in transports:
        pool = getattr(transport, "_pool", None)
        if type(transport) is not httpx.AsyncHTTPTransport or type(pool) not in native_pools:
            # SOCKS proxy negotiation in httpcore uses a separate backend path.
            raise UnsupportedBudgetTransport(error)
        if (
            not isinstance(getattr(pool, "_network_backend", None), httpcore.AsyncNetworkBackend)
            or pool.connections
        ):
            raise UnsupportedBudgetTransport(error)
    for transport in transports:
        pool = transport._pool
        pool._network_backend = _Backend(pool._network_backend, budget, group)
    return client
