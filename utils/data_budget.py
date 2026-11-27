"""Bound application-stream bytes per scan, across all tasks, redirects and retries.

Writes are charged on submission (a failing transport may already have sent part).
Reads are reserved before I/O and charged on delivery. DNS, TCP, TLS records,
kernel/transport read-ahead and retransmissions are outside this layer.
"""

import asyncio
import contextlib
import contextvars
import functools
import threading

from utils.scan_control import ScanController, ScanStopped

_current = contextvars.ContextVar("scan_data_budget", default=None)
_READ_CHUNK = 4096


class FeedBudgetLimit(Exception):
    """Feed quota cannot admit more I/O; completed feeds may still be tested."""


def current_budget():
    return _current.get()


@contextlib.contextmanager
def scan_budget(limit, controller):
    budget = DataBudget(limit, controller) if limit is not None else None
    token = _current.set(budget)
    try:
        yield budget
    finally:
        _current.reset(token)


def standalone_collection(method):
    """Apply the configured feed cap even when collect runs without a scan."""

    @functools.wraps(method)
    async def bounded(self):
        limit = getattr(getattr(self.config, "scan", None), "data_budget_bytes", None)
        if limit is None or current_budget() is not None:
            return await method(self)
        controller = getattr(self.config, "_scan_controller", None) or ScanController()
        with scan_budget(limit, controller):
            return await method(self)

    return bounded


class DataBudget:
    def __init__(self, limit, controller):
        if type(limit) is not int or not 1 <= limit <= 2**53 - 1:
            raise ValueError("scan.data_budget_bytes must be a positive safe integer")
        self.limit = limit
        self.controller = controller
        self.used = {"feed": 0, "probe": 0}
        self.reserved = {"feed": 0, "probe": 0}
        self.blocked = {"feed": False, "probe": False}
        self._lock = threading.Lock()

    def _available(self, group):
        total = self.limit - sum(self.used.values()) - sum(self.reserved.values())
        if group == "feed":
            return min(total, self.limit // 2 - self.used["feed"] - self.reserved["feed"])
        return total

    def _reject(self, group):
        self.blocked[group] = True
        if group == "feed":
            raise FeedBudgetLimit()
        self.controller.request_stop("data_budget")
        raise ScanStopped("data_budget")

    def check(self, group):
        self.controller.check()
        with self._lock:
            if self._available(group) <= 0:
                self._reject(group)

    def charge_write(self, size, group):
        if not size:
            return
        self.controller.check()
        with self._lock:
            if size > self._available(group):
                self._reject(group)
            self.used[group] += size

    async def read(self, read, size, group):
        if not size:
            return b""
        self.controller.check()
        with self._lock:
            count = min(self._available(group), size, _READ_CHUNK)
            if count <= 0:
                self._reject(group)
            self.reserved[group] += count
        delivered = 0
        try:
            data = await read(count)
            delivered = len(data)
            if delivered > count:
                raise RuntimeError("Network backend exceeded its bounded read")
            return data
        finally:
            with self._lock:
                self.reserved[group] -= count
                self.used[group] += delivered

    def summary(self):
        with self._lock:
            return {
                "scope": "application_stream_bytes",
                "limit_bytes": self.limit,
                "feed_limit_bytes": self.limit // 2,
                "feed_bytes": self.used["feed"],
                "probe_bytes": self.used["probe"],
                "used_bytes": sum(self.used.values()),
                "feed_limited": self.blocked["feed"],
                "probe_limited": self.blocked["probe"],
            }


class _ProbeReader:
    def __init__(self, reader, budget, limit):
        self.reader, self.budget, self.limit = reader, budget, limit

    async def read(self, size):
        if size < 0:
            raise ValueError("Metered probe reads must be bounded")
        return await self.budget.read(self.reader.read, size, "probe")

    async def readexactly(self, size):
        if size < 0:
            raise ValueError("Negative read size")
        data = bytearray()
        while len(data) < size:
            part = await self.read(size - len(data))
            if not part:
                raise asyncio.IncompleteReadError(bytes(data), size)
            data.extend(part)
        return bytes(data)

    async def readuntil(self, separator):
        # Never consume bytes past a CONNECT header before upgrading to TLS.
        data = bytearray()
        while not data.endswith(separator):
            if len(data) > self.limit + len(separator) - 1:
                raise asyncio.LimitOverrunError("Header exceeds reader limit", len(data))
            part = await self.read(1)
            if not part:
                raise asyncio.IncompleteReadError(bytes(data), None)
            data.extend(part)
        return bytes(data)


class _ProbeWriter:
    def __init__(self, writer, budget):
        self.writer, self.budget = writer, budget

    def write(self, data):
        self.budget.charge_write(len(data), "probe")
        self.writer.write(data)

    def __getattr__(self, name):
        return getattr(self.writer, name)


async def open_probe_connection(*args, **kwargs):
    budget = current_budget()
    if budget is not None:
        budget.check("probe")
    reader, writer = await asyncio.open_connection(*args, **kwargs)
    if budget is None:
        return reader, writer
    return _ProbeReader(reader, budget, kwargs.get("limit", 65536)), _ProbeWriter(writer, budget)
