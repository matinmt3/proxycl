"""Load and validate config.yaml into typed structures."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional
from urllib.parse import unquote


@dataclass
class SourceConfig:
    name: str
    type: str
    url: str
    enabled: bool = True


@dataclass
class WebSourceConfig:
    name: str
    type: str
    url: str
    protocol: str = "http"
    enabled: bool = True


@dataclass
class TestingConfig:
    workers: int = 200
    timeout_seconds: float = 5.0
    retries: int = 3
    connect_timeout_seconds: float = 3.0
    mtproto_profile: str = "telegram_session"
    mtproto_workers: int = 16
    auth_timeout_seconds: float = 12.0
    ping_timeout_seconds: float = 3.0
    ping_count: int = 3
    ping_interval_seconds: float = 0.5
    telegram_dc_ids: List[int] = field(default_factory=lambda: [2, 4])


@dataclass
class ScoringConfig:
    latency_weight: float = 0.35
    success_rate_weight: float = 0.35
    stability_weight: float = 0.20
    timeout_weight: float = 0.10
    max_latency_ms: float = 2000.0
    telegram_reliability_weight: float = 0.60
    telegram_latency_weight: float = 0.30
    telegram_stability_weight: float = 0.10
    policy: str = "v1"

    def normalized(self) -> "ScoringConfig":
        total = self.latency_weight + self.success_rate_weight + self.stability_weight + self.timeout_weight
        if total <= 0:
            return ScoringConfig()
        return ScoringConfig(
            policy=self.policy,
            latency_weight=self.latency_weight / total,
            success_rate_weight=self.success_rate_weight / total,
            stability_weight=self.stability_weight / total,
            timeout_weight=self.timeout_weight / total,
            max_latency_ms=self.max_latency_ms,
            telegram_reliability_weight=self.telegram_reliability_weight,
            telegram_latency_weight=self.telegram_latency_weight,
            telegram_stability_weight=self.telegram_stability_weight,
        )


@dataclass
class OutputConfig:
    folder: str = "output"
    min_score: float = 0.0
    max_latency_ms: float = 5000.0
    top_sizes: List[int] = field(default_factory=lambda: [10, 50, 100])
    mtproto_min_successes: int = 3
    mtproto_min_success_rate: float = 0.8
    mtproto_max_ping_p95_ms: float = 1500.0
    mtproto_max_ping_jitter_ms: float = 500.0
    proof_max_age_minutes: float = 30.0


@dataclass
class SchedulerConfig:
    mode: str = "manual"
    interval_minutes: int = 15


@dataclass
class DashboardConfig:
    host: str = "127.0.0.1"
    port: int = 8000


@dataclass
class LoggingConfig:
    level: str = "INFO"
    log_dir: str = "logs"


@dataclass
class ScanConfig:
    strategy: str = "staged"
    prefilter: bool = True
    finalists: int = 20
    finalist_retries: int = 5
    finalist_ping_count: int = 10
    finalist_ping_interval_seconds: float = 1.0
    finalist_reconnect_delay_seconds: float = 2.0
    finalist_workers: int = 4
    network: str = "default"
    resume: bool = False
    checkpoint_enabled: bool = True
    checkpoint_max_age_minutes: float = 30.0
    history_enabled: bool = True
    source_health_enabled: bool = True
    source_failure_threshold: int = 3
    source_cooldown_minutes: float = 30.0
    adaptive_workers: bool = True
    time_budget_seconds: float | None = None
    finalist_reserve_fraction: float = 0.4
    refresh_stale_on_resume: bool = True
    data_budget_bytes: int | None = None

    def validate(self):
        if self.strategy not in ("staged", "single"):
            raise ValueError("scan.strategy must be staged or single")
        for name in (
            "prefilter",
            "resume",
            "checkpoint_enabled",
            "history_enabled",
            "source_health_enabled",
            "adaptive_workers",
            "refresh_stale_on_resume",
        ):
            if type(getattr(self, name)) is not bool:
                raise ValueError(f"scan.{name} must be true or false")
        if not isinstance(self.network, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", self.network):
            raise ValueError("scan.network must be 1-32 letters, digits, underscores or hyphens")
        self.network = self.network.lower()
        if self.network in {
            "con",
            "prn",
            "aux",
            "nul",
            *(f"com{i}" for i in range(1, 10)),
            *(f"lpt{i}" for i in range(1, 10)),
        }:
            raise ValueError("scan.network cannot be a reserved device name")
        limits = {
            "finalists": (1, 100),
            "finalist_retries": (1, 20),
            "finalist_ping_count": (3, 10),
            "finalist_workers": (1, 16),
            "source_failure_threshold": (2, 20),
        }
        for name, (minimum, maximum) in limits.items():
            value = _number(getattr(self, name), f"scan.{name}", integer=True)
            if not minimum <= value <= maximum:
                raise ValueError(f"scan.{name} must be between {minimum} and {maximum}")
        for name, minimum, maximum in (
            ("finalist_ping_interval_seconds", 0.1, 5),
            ("finalist_reconnect_delay_seconds", 0, 60),
            ("checkpoint_max_age_minutes", 1, 1440),
            ("source_cooldown_minutes", 1, 1440),
        ):
            value = _number(getattr(self, name), f"scan.{name}")
            if not minimum <= value <= maximum:
                raise ValueError(f"scan.{name} must be between {minimum} and {maximum}")
        if self.resume and not self.checkpoint_enabled:
            raise ValueError("scan.resume requires checkpoint_enabled")
        if self.data_budget_bytes is not None and (
            type(self.data_budget_bytes) is not int or not 1 <= self.data_budget_bytes <= 2**53 - 1
        ):
            raise ValueError("scan.data_budget_bytes must be a positive safe integer or null")
        if self.time_budget_seconds is not None:
            budget = _number(self.time_budget_seconds, "scan.time_budget_seconds")
            if not 0.05 <= budget <= 86400:
                raise ValueError("scan.time_budget_seconds must be between 0.05 and 86400 or null")
        if not 0.1 <= _number(self.finalist_reserve_fraction, "scan.finalist_reserve_fraction") <= 0.8:
            raise ValueError("scan.finalist_reserve_fraction must be between 0.1 and 0.8")
        return self


def _section(raw: dict, name: str, model):
    value = raw.get(name)
    if value is None:
        value = {}
    if not isinstance(value, dict):
        raise ValueError(f"{name} must be a YAML mapping")
    try:
        return model(**value)
    except TypeError as exc:
        raise ValueError(f"Invalid {name} settings: {exc}") from exc


def _number(value, name: str, *, positive: bool = False, integer: bool = False):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{name} must be a finite number")
    if integer and not isinstance(value, int):
        raise ValueError(f"{name} must be an integer")
    if positive and value <= 0:
        raise ValueError(f"{name} must be greater than zero")
    return value


def _text(value, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string")
    return value.strip()


def _absolute_path(value: str, base: Path) -> str:
    path = Path(value).expanduser()
    return str((path if path.is_absolute() else base / path).resolve())


def _yaml_mapping(path: Path, label: str) -> dict:
    import yaml

    if not path.exists():
        raise FileNotFoundError(f"{label.capitalize()} file not found: {path}")
    with path.open("r", encoding="utf-8") as handle:
        try:
            raw = yaml.safe_load(handle)
        except yaml.YAMLError as exc:
            raise ValueError(f"Invalid YAML in {path}: {exc}") from exc
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise ValueError(f"The {label} must contain a YAML mapping")
    return raw


def _sources(data, section: str):
    if data is None:
        data = []
    if not isinstance(data, list):
        raise ValueError(f"{section} must be a YAML list")
    web = section == "web_sources"
    model = WebSourceConfig if web else SourceConfig
    supported = {"github_raw", "http_txt", "http_json", "json_feed"}
    if not web:
        supported.add("telegram_channel")
    sources = []
    for index, value in enumerate(data, 1):
        prefix = f"{section}[{index}]"
        if not isinstance(value, dict):
            raise ValueError(f"{prefix} must be a YAML mapping")
        try:
            source = model(**value)
        except TypeError as exc:
            raise ValueError(f"Invalid {prefix}: {exc}") from exc
        source.name = _text(source.name, f"{prefix}.name")
        source.url = _text(source.url, f"{prefix}.url")
        source.type = _text(source.type, f"{prefix}.type")
        if source.type not in supported:
            label = "web source" if web else "source"
            raise ValueError(f"Unsupported {label} type: {source.type}")
        if not isinstance(source.enabled, bool):
            raise ValueError(f"{prefix}.enabled must be true or false (without quotes)")
        if web:
            source.protocol = _text(source.protocol, f"{prefix}.protocol")
            if source.protocol not in {"http", "https", "socks4", "socks5"}:
                raise ValueError(f"{prefix}.protocol must be http, https, socks4, or socks5")
        sources.append(source)
    return sources


@dataclass
class AppConfig:
    sources: List[SourceConfig]
    testing: TestingConfig
    scoring: ScoringConfig
    output: OutputConfig
    scheduler: SchedulerConfig
    dashboard: DashboardConfig
    logging: LoggingConfig
    _path: Optional[Path] = None
    web_sources: List[WebSourceConfig] = field(default_factory=list)
    scan: ScanConfig = field(default_factory=ScanConfig)
    webproxy_sources: List[SourceConfig] = field(default_factory=list)

    @classmethod
    def load(cls, path: str | Path | None = None) -> "AppConfig":
        # The built-in config works even when main.py is invoked from another directory.
        p = Path(path).expanduser() if path is not None else Path(__file__).with_name("config.yaml")
        p = p.resolve()
        raw = _yaml_mapping(p, "config")
        allowed = {
            "sources",
            "web_sources",
            "webproxy_sources",
            "source_catalog",
            "testing",
            "scoring",
            "output",
            "scheduler",
            "dashboard",
            "logging",
            "scan",
        }
        unknown = set(raw) - allowed
        if unknown:
            raise ValueError(f"Unknown config section(s): {', '.join(str(key) for key in unknown)}")

        # Keep old external configs isolated: a catalog is opt-in, and explicit
        # mode lists override it independently, including an explicit empty list.
        base = p.parent.parent if p.parent.name == "config" and p.name == "config.yaml" else p.parent
        catalog = {}
        if raw.get("source_catalog") is not None:
            location = _text(raw["source_catalog"], "source_catalog")
            catalog = _yaml_mapping(Path(_absolute_path(location, base)), "catalog")
            unknown_catalog = set(catalog) - {"sources", "web_sources", "webproxy_sources"}
            if unknown_catalog:
                raise ValueError(
                    f"Unknown catalog section(s): {', '.join(str(key) for key in unknown_catalog)}"
                )
        sources = _sources(raw.get("sources") if "sources" in raw else catalog.get("sources"), "sources")
        web_sources = _sources(
            raw.get("web_sources") if "web_sources" in raw else catalog.get("web_sources"), "web_sources"
        )
        webproxy_sources = _sources(
            raw.get("webproxy_sources") if "webproxy_sources" in raw else catalog.get("webproxy_sources"),
            "webproxy_sources",
        )

        testing = _section(raw, "testing", TestingConfig)
        scoring = _section(raw, "scoring", ScoringConfig)
        output = _section(raw, "output", OutputConfig)
        scheduler = _section(raw, "scheduler", SchedulerConfig)
        dashboard = _section(raw, "dashboard", DashboardConfig)
        logging_cfg = _section(raw, "logging", LoggingConfig)
        scan_cfg = _section(raw, "scan", ScanConfig).validate()

        for name in ("workers", "retries", "mtproto_workers", "ping_count"):
            _number(getattr(testing, name), f"testing.{name}", positive=True, integer=True)
        for name in (
            "timeout_seconds",
            "connect_timeout_seconds",
            "auth_timeout_seconds",
            "ping_timeout_seconds",
        ):
            _number(getattr(testing, name), f"testing.{name}", positive=True)
        if testing.mtproto_profile not in ("telegram_session", "transport"):
            raise ValueError("testing.mtproto_profile must be telegram_session or transport")
        if not 3 <= testing.ping_count <= 10:
            raise ValueError("testing.ping_count must be between 3 and 10")
        if not 0 <= _number(testing.ping_interval_seconds, "testing.ping_interval_seconds") <= 5:
            raise ValueError("testing.ping_interval_seconds must be between 0 and 5")
        for name, maximum in (("auth_timeout_seconds", 120), ("ping_timeout_seconds", 60)):
            if getattr(testing, name) > maximum:
                raise ValueError(f"testing.{name} must be at most {maximum}")
        if (
            not isinstance(testing.telegram_dc_ids, list)
            or len(testing.telegram_dc_ids) < 2
            or any(type(dc) is not int or not 1 <= dc <= 5 for dc in testing.telegram_dc_ids)
            or len(set(testing.telegram_dc_ids)) != len(testing.telegram_dc_ids)
        ):
            raise ValueError("testing.telegram_dc_ids must contain at least two distinct DC IDs from 1 to 5")
        for name in ("latency_weight", "success_rate_weight", "stability_weight", "timeout_weight"):
            if _number(getattr(scoring, name), f"scoring.{name}") < 0:
                raise ValueError(f"scoring.{name} cannot be negative")
        if (
            sum(
                getattr(scoring, name)
                for name in ("latency_weight", "success_rate_weight", "stability_weight", "timeout_weight")
            )
            <= 0
        ):
            raise ValueError("At least one scoring weight must be greater than zero")
        _number(scoring.max_latency_ms, "scoring.max_latency_ms", positive=True)
        if scoring.policy not in ("v1", "v2-experimental"):
            raise ValueError("scoring.policy must be v1 or v2-experimental")
        if not 1 <= _number(output.proof_max_age_minutes, "output.proof_max_age_minutes") <= 1440:
            raise ValueError("output.proof_max_age_minutes must be between 1 and 1440")
        strict_weights = (
            "telegram_reliability_weight",
            "telegram_latency_weight",
            "telegram_stability_weight",
        )
        for name in strict_weights:
            if _number(getattr(scoring, name), f"scoring.{name}") < 0:
                raise ValueError(f"scoring.{name} cannot be negative")
        if sum(getattr(scoring, name) for name in strict_weights) <= 0:
            raise ValueError("At least one Telegram scoring weight must be greater than zero")
        _number(output.max_latency_ms, "output.max_latency_ms", positive=True)
        _number(output.mtproto_min_successes, "output.mtproto_min_successes", positive=True, integer=True)
        if output.mtproto_min_successes < 3:
            raise ValueError("output.mtproto_min_successes must be at least 3")
        if not 0.8 <= _number(output.mtproto_min_success_rate, "output.mtproto_min_success_rate") <= 1:
            raise ValueError("output.mtproto_min_success_rate must be between 0.8 and 1")
        for name in ("mtproto_max_ping_p95_ms", "mtproto_max_ping_jitter_ms"):
            _number(getattr(output, name), f"output.{name}", positive=True)
        if not 0 <= _number(output.min_score, "output.min_score") <= 1:
            raise ValueError("output.min_score must be between 0 and 1")
        if not isinstance(output.top_sizes, list):
            raise ValueError("output.top_sizes must be a list of positive integers")
        for size in output.top_sizes:
            _number(size, "output.top_sizes entry", positive=True, integer=True)
        output.top_sizes = list(dict.fromkeys(output.top_sizes))
        if scheduler.mode not in {"manual", "continuous", "scheduler"}:
            raise ValueError("scheduler.mode must be manual, continuous, or scheduler")
        _number(scheduler.interval_minutes, "scheduler.interval_minutes", positive=True, integer=True)
        dashboard.host = _text(dashboard.host, "dashboard.host")
        _number(dashboard.port, "dashboard.port", positive=True, integer=True)
        if dashboard.port > 65535:
            raise ValueError("dashboard.port must be between 1 and 65535")
        logging_cfg.level = _text(logging_cfg.level, "logging.level").upper()
        if logging_cfg.level not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL", "NOTSET"}:
            raise ValueError("logging.level must be DEBUG, INFO, WARNING, ERROR, CRITICAL, or NOTSET")

        # Match the repository's config/config.yaml layout; external configs resolve
        # their paths against their own containing directory.
        output.folder = _absolute_path(_text(output.folder, "output.folder"), base)
        logging_cfg.log_dir = _absolute_path(_text(logging_cfg.log_dir, "logging.log_dir"), base)
        for source in [*sources, *web_sources, *webproxy_sources]:
            if source.url.startswith("file://"):
                local = unquote(source.url[len("file://") :])
                if not local:
                    raise ValueError(f"Empty local file path for source: {source.name}")
                # pathlib.as_uri() produces file:///C:/... on Windows; remove
                # its URI-only slash while retaining POSIX absolute paths.
                if local.startswith("/") and Path(local[1:]).drive and Path(local[1:]).is_absolute():
                    local = local[1:]
                source.url = "file://" + _absolute_path(local, base)

        return cls(
            sources=sources,
            testing=testing,
            scoring=scoring,
            output=output,
            scheduler=scheduler,
            dashboard=dashboard,
            logging=logging_cfg,
            _path=p,
            web_sources=web_sources,
            scan=scan_cfg,
            webproxy_sources=webproxy_sources,
        )
