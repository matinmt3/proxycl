"""Probe MTProxy transports and verify authenticated Telegram sessions.

Supports raw, dd padded, and ee FakeTLS secrets. This unauthenticated probe
checks the proxy's ability to answer MTProto; it does not log in, create an
authorization key, or authenticate the Telegram server's RSA identity. The
default strict runner uses test_proxy_strict instead: pinned server identity,
an in-memory key and repeated encrypted Telegram ping/pong exchanges.
Protocol references: core.telegram.org/mtproto/mtproto-transports and TDLib's
mtproto_api.tl, ProxySecret.cpp, TlsInit.cpp, and TcpTransport.cpp.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import math
import os
import socket
import ssl
import struct
import time

from Crypto.Cipher import AES
from Crypto.Util import Counter

from tester.faketls import (
    authenticate_server_hello,
    build_client_hello,
    read_tls_record,
    wrap_tls_payload,
    wrap_tls_stream,
)
from tester.secrets import ProxySecret, decode_secret, normalize_port, normalize_server
from utils.budget_http import UnsupportedBudgetTransport
from utils.data_budget import open_probe_connection
from utils.models import FailureReason, Proxy, TestSample

ABRIDGED_TAG = b"\xef" * 4
PADDED_TAG = b"\xdd" * 4
REQ_PQ_MULTI = 0xBE7E8EF1
RES_PQ = 0x05162463
VECTOR = 0x1CB5C415
MAX_PROBE_RESPONSE = 4096
logger = logging.getLogger("mtselector.protocol")
_FORBIDDEN_FIRST_WORDS = {b"HEAD", b"POST", b"GET ", b"OPTI", b"\x16\x03\x01\x02", PADDED_TAG, b"\xee" * 4}


def _connection_failure_reason(exc: BaseException) -> FailureReason:
    """Preserve DNS/TLS causes wrapped by the certified WEB HTTP carrier."""
    causes, current = [], exc
    for _ in range(10):
        if current is None or any(current is previous for previous in causes):
            break
        causes.append(current)
        current = current.__cause__ or current.__context__
    if any(isinstance(item, ssl.SSLError) for item in causes):
        return FailureReason.TLS_ERROR
    if any(isinstance(item, socket.gaierror) for item in causes):
        return FailureReason.DNS_ERROR
    if any(isinstance(item, TimeoutError) for item in causes):
        return FailureReason.TCP_TIMEOUT
    if isinstance(exc, OSError):
        return FailureReason.TCP_REFUSED
    if isinstance(exc, ValueError):
        return FailureReason.HANDSHAKE_INVALID
    return FailureReason.UNKNOWN


def _make_aes_ctr(key: bytes, iv: bytes):
    ctr = Counter.new(128, initial_value=int.from_bytes(iv, "big"))
    return AES.new(key, AES.MODE_CTR, counter=ctr)


def _build_transport(secret: ProxySecret, dc_id: int = 2):
    for _ in range(100):
        raw = bytearray(os.urandom(64))
        if raw[0] != 0xEF and bytes(raw[:4]) not in _FORBIDDEN_FIRST_WORDS and raw[4:8] != bytes(4):
            break
    else:
        raise ValueError("Could not generate an obfuscated header")
    raw[56:60] = PADDED_TAG if secret.padded else ABRIDGED_TAG
    raw[60:62] = struct.pack("<h", dc_id)
    key = hashlib.sha256(bytes(raw[8:40]) + secret.key).digest()
    iv = bytes(raw[40:56])
    reversed_header = bytes(raw[::-1])
    decrypt_key = hashlib.sha256(reversed_header[8:40] + secret.key).digest()
    decrypt_iv = reversed_header[40:56]
    encryptor = _make_aes_ctr(key, iv)
    encrypted = encryptor.encrypt(raw)
    header = bytes(raw[:56]) + encrypted[56:64]
    return header, encryptor, _make_aes_ctr(decrypt_key, decrypt_iv), key, iv


def build_obfuscated_handshake(secret_hex: str, dc_id: int = 2) -> tuple[bytes, bytes, bytes]:
    """Compatibility helper returning the header and outgoing key/IV.

    The caller must advance its AES stream by 64 bytes before encrypting data.
    Runtime exchange uses _build_transport to retain that stream automatically.
    """
    header, _, _, key, iv = _build_transport(decode_secret(secret_hex), dc_id)
    return header, key, iv


def _unencrypted_message(body: bytes) -> bytes:
    message_id = (time.time_ns() * (1 << 32) // 1_000_000_000) & ~3
    return struct.pack("<QQI", 0, message_id, len(body)) + body


def build_abridged_probe(nonce: bytes | None = None) -> bytes:
    """Build an unauthenticated req_pq_multi envelope with a fresh 128-bit nonce."""
    nonce = os.urandom(16) if nonce is None else nonce
    if len(nonce) != 16:
        raise ValueError("Probe nonce must be 16 bytes")
    packet = _unencrypted_message(struct.pack("<I", REQ_PQ_MULTI) + nonce)
    return bytes([len(packet) // 4]) + packet


def _build_probe(nonce: bytes, padded: bool) -> bytes:
    abridged = build_abridged_probe(nonce)
    if not padded:
        return abridged
    padding = os.urandom(os.urandom(1)[0] % 16)
    packet = abridged[1:] + padding
    return struct.pack("<I", len(packet)) + packet


class _EncryptedReader:
    def __init__(self, reader, decryptor, fake_tls: bool):
        self.reader = reader
        self.decryptor = decryptor
        self.fake_tls = fake_tls
        self.buffer = bytearray()

    async def readexactly(self, count: int) -> bytes:
        if not self.fake_tls:
            return self.decryptor.decrypt(await self.reader.readexactly(count))
        while len(self.buffer) < count:
            record = await read_tls_record(self.reader, 23)
            self.buffer.extend(self.decryptor.decrypt(record[5:]))
        result = bytes(self.buffer[:count])
        del self.buffer[:count]
        return result


async def _read_frame(reader: _EncryptedReader, padded: bool, maximum: int = MAX_PROBE_RESPONSE) -> bytes:
    if padded:
        size = int.from_bytes(await reader.readexactly(4), "little")
    else:
        prefix = (await reader.readexactly(1))[0]
        if prefix == 0x7F:
            words = int.from_bytes(await reader.readexactly(3), "little")
            if words < 127:
                raise ValueError("Noncanonical abridged length")
            size = words * 4
        elif 0 < prefix < 0x7F:
            size = prefix * 4
        else:
            raise ValueError("Invalid abridged length")
    if not 20 <= size <= maximum:
        raise ValueError("Invalid MTProto response length")
    return await reader.readexactly(size)


def validate_res_pq(packet: bytes, nonce: bytes, padded: bool = False) -> bool:
    """Reject arbitrary banners, echo servers, malformed TL, and mismatched nonces."""
    if len(nonce) != 16 or len(packet) < 20:
        return False
    auth_key_id, message_id, body_size = struct.unpack_from("<QQI", packet)
    padding_size = len(packet) - 20 - body_size
    if auth_key_id != 0 or message_id % 2 != 1 or body_size % 4 or body_size < 56:
        return False
    if padding_size < 0 or padding_size > (15 if padded else 0):
        return False
    body = packet[20 : 20 + body_size]
    if struct.unpack_from("<I", body)[0] != RES_PQ or body[4:20] != nonce:
        return False
    # resPQ contains server_nonce:int128, pq:string, Vector<long> fingerprints.
    offset = 36
    pq_size = body[offset]
    if not 1 <= pq_size <= 8:
        return False
    offset += 1 + pq_size
    offset += (-offset) % 4
    if len(body) < offset + 8:
        return False
    constructor, count = struct.unpack_from("<II", body, offset)
    return constructor == VECTOR and 1 <= count <= 64 and offset + 8 + count * 8 == len(body)


async def _exchange_probe(reader, writer, secret: ProxySecret) -> None:
    if secret.domain:
        hello = build_client_hello(secret)
        writer.write(hello)
        await writer.drain()
        await authenticate_server_hello(reader, secret, hello)
    header, encryptor, decryptor, _, _ = _build_transport(secret)
    nonce = os.urandom(16)
    payload = header + encryptor.encrypt(_build_probe(nonce, secret.padded))
    writer.write(wrap_tls_payload(payload, first=True) if secret.domain else payload)
    await writer.drain()
    packet = await _read_frame(_EncryptedReader(reader, decryptor, bool(secret.domain)), secret.padded)
    if not validate_res_pq(packet, nonce, secret.padded):
        raise ValueError("Proxy did not return a valid nonce-matched MTProto resPQ")


class _SessionTransport:
    """Retain both AES streams across the entire auth/session exchange."""

    def __init__(self, reader, writer, secret: ProxySecret, dc_id: int, *, maximum: int = MAX_PROBE_RESPONSE):
        if type(maximum) is not int or not MAX_PROBE_RESPONSE <= maximum <= 2 * 1024 * 1024:
            raise ValueError("Invalid MTProto packet limit")
        self.maximum = maximum
        self.writer, self.secret = writer, secret
        self.header, self.encryptor, decryptor, _, _ = _build_transport(secret, dc_id)
        self.reader = _EncryptedReader(reader, decryptor, bool(secret.domain))
        self.first = True

    async def send(self, packet: bytes) -> None:
        if not packet or len(packet) % 4 or len(packet) > self.maximum:
            raise ValueError("Invalid MTProto session packet size")
        if self.secret.padded:
            padded = packet + os.urandom(os.urandom(1)[0] % 16)
            framed = struct.pack("<I", len(padded)) + padded
        else:
            words = len(packet) // 4
            framed = (bytes([words]) if words < 127 else b"\x7f" + words.to_bytes(3, "little")) + packet
        encrypted = (self.header if self.first else b"") + self.encryptor.encrypt(framed)
        self.writer.write(wrap_tls_stream(encrypted, first=self.first) if self.secret.domain else encrypted)
        self.first = False
        await self.writer.drain()

    async def receive(self) -> bytes:
        packet = await _read_frame(self.reader, self.secret.padded, self.maximum)
        # The outer padded transport is independent of MTProto's inner padding.
        if packet[:8] == bytes(8):
            size = int.from_bytes(packet[16:20], "little")
            length = 20 + size
            # TDLib's clear-message reader/handshake tolerates auth padding
            # beyond the transport's ordinary 0..15 bytes. Real MTProxies
            # append it too. Bound it defensively, then authenticate the actual
            # declared object through the pinned RSA/DH/session exchange.
            if size < 4 or size % 4 or not 0 <= len(packet) - length <= 1024:
                raise ValueError("Invalid unencrypted session envelope")
            return packet[:length]
        if len(packet) < 72:
            raise ValueError("Encrypted session packet is too short")
        padding = (len(packet) - 24) % 16
        if padding and not self.secret.padded:
            raise ValueError("Invalid encrypted session envelope")
        return packet[:-padding] if padding else packet


async def test_proxy_strict(
    proxy: Proxy,
    connect_timeout: float = 3.0,
    handshake_timeout: float = 12.0,
    *,
    dc_id: int = 2,
    ping_count: int = 3,
    ping_interval: float = 0.5,
    ping_timeout: float = 3.0,
) -> TestSample:
    """Require a real authenticated MTProto2 session through this exact proxy.

    No account login or application API credentials are used. Key material is
    kept only in memory; the session verifier attempts bounded server cleanup.
    A cancelled attempt stays cancelled and is never recorded as a failure.
    """
    from tester.telegram_session import verify_session

    if isinstance(dc_id, bool) or not isinstance(dc_id, int) or dc_id not in range(1, 6):
        raise ValueError("Telegram DC must be an integer between 1 and 5")
    if isinstance(ping_count, bool) or not isinstance(ping_count, int) or not 2 <= ping_count <= 10:
        raise ValueError("Strict ping_count must be between 2 and 10")
    for name, value, allow_zero in (
        ("connect_timeout", connect_timeout, False),
        ("handshake_timeout", handshake_timeout, False),
        ("ping_timeout", ping_timeout, False),
        ("ping_interval", ping_interval, True),
    ):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError(f"{name} must be finite")
        if value < 0 or (value == 0 and not allow_zero):
            raise ValueError(f"{name} must be positive")
    start = time.perf_counter()
    writer, tcp_latency_ms = None, None

    def failed(reason):
        return TestSample(
            success=False,
            failure_reason=reason,
            tcp_latency_ms=tcp_latency_ms,
            total_latency_ms=(time.perf_counter() - start) * 1000,
            verification_level="telegram_session",
            dc_id=dc_id,
        )

    try:
        secret = decode_secret(proxy.secret)
    except ValueError:
        return failed(FailureReason.SECRET_INVALID)
    try:
        server, port = normalize_server(getattr(proxy, "host", proxy.server)), normalize_port(proxy.port)
    except ValueError:
        return failed(FailureReason.DNS_ERROR)
    try:
        connection_started = time.perf_counter()
        if getattr(proxy, "protocol", None) == "webproxy":
            from telegram_webproxy.carrier import open_connection

            reader, writer = await open_connection(proxy, timeout=connect_timeout + handshake_timeout)
        else:
            reader, writer = await asyncio.wait_for(open_probe_connection(server, port), connect_timeout)
        tcp_latency_ms = (time.perf_counter() - connection_started) * 1000
    except UnsupportedBudgetTransport:
        raise
    except Exception as exc:
        return failed(_connection_failure_reason(exc))
    try:
        if secret.domain:
            async with asyncio.timeout(handshake_timeout):
                hello = build_client_hello(secret)
                writer.write(hello)
                await writer.drain()
                await authenticate_server_hello(reader, secret, hello)
        transport = _SessionTransport(reader, writer, secret, dc_id)
        verification = await verify_session(
            transport.send,
            transport.receive,
            dc_id,
            ping_count=ping_count,
            ping_interval=ping_interval,
            auth_timeout=handshake_timeout,
            ping_timeout=ping_timeout,
        )
        rtts = verification.ping_rtts_ms
        if (
            not verification.authenticated
            or len(rtts) != ping_count
            or any(
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
                or value < 0
                for value in rtts
            )
        ):
            raise ValueError("Incomplete authenticated Telegram ping evidence")
        return TestSample(
            success=True,
            tcp_latency_ms=tcp_latency_ms,
            handshake_latency_ms=verification.handshake_ms,
            total_latency_ms=(time.perf_counter() - start) * 1000,
            verification_level="telegram_session",
            dc_id=dc_id,
            ping_rtts_ms=list(rtts),
        )
    except TimeoutError:
        return failed(FailureReason.HANDSHAKE_TIMEOUT)
    except (ValueError, asyncio.IncompleteReadError, OSError) as exc:
        logger.debug("Strict Telegram verification rejected: %s", type(exc).__name__)
        return failed(FailureReason.HANDSHAKE_INVALID)
    except Exception:
        return failed(FailureReason.UNKNOWN)
    finally:
        if writer is not None:
            writer.close()
            try:
                await asyncio.wait_for(writer.wait_closed(), timeout=0.5)
            except (OSError, TimeoutError):
                pass


async def test_proxy_once(
    proxy: Proxy, connect_timeout: float = 3.0, handshake_timeout: float = 5.0
) -> TestSample:
    start = time.perf_counter()
    writer = None
    tcp_latency_ms = None

    def failed(reason: FailureReason) -> TestSample:
        return TestSample(
            success=False,
            failure_reason=reason,
            tcp_latency_ms=tcp_latency_ms,
            total_latency_ms=(time.perf_counter() - start) * 1000,
        )

    try:
        secret = decode_secret(proxy.secret)
    except ValueError:
        return failed(FailureReason.SECRET_INVALID)
    try:
        server = normalize_server(getattr(proxy, "host", proxy.server))
        port = normalize_port(proxy.port)
    except ValueError:
        return failed(FailureReason.DNS_ERROR)
    try:
        connect_start = time.perf_counter()
        if getattr(proxy, "protocol", None) == "webproxy":
            from telegram_webproxy.carrier import open_connection

            reader, writer = await open_connection(proxy, timeout=connect_timeout + handshake_timeout)
        else:
            reader, writer = await asyncio.wait_for(
                open_probe_connection(server, port), timeout=connect_timeout
            )
        tcp_latency_ms = (time.perf_counter() - connect_start) * 1000
    except UnsupportedBudgetTransport:
        raise
    except Exception as exc:
        return failed(_connection_failure_reason(exc))
    try:
        handshake_start = time.perf_counter()
        await asyncio.wait_for(_exchange_probe(reader, writer, secret), timeout=handshake_timeout)
        return TestSample(
            success=True,
            tcp_latency_ms=tcp_latency_ms,
            handshake_latency_ms=(time.perf_counter() - handshake_start) * 1000,
            total_latency_ms=(time.perf_counter() - start) * 1000,
        )
    except asyncio.TimeoutError:
        return failed(FailureReason.HANDSHAKE_TIMEOUT)
    except (ValueError, asyncio.IncompleteReadError, OSError):
        return failed(FailureReason.HANDSHAKE_INVALID)
    except Exception:
        return failed(FailureReason.UNKNOWN)
    finally:
        if writer is not None:
            writer.close()
            try:
                await asyncio.wait_for(writer.wait_closed(), timeout=0.5)
            except (OSError, asyncio.TimeoutError):
                pass
