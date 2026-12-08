"""Load and validate an experiment YAML file into frozen dataclasses (fail fast, clear messages)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from pqc_iot.network_sim import LinkProfile
from pqc_iot.network_sim.stack import COAP_BLOCK_SIZES
from pqc_iot.registry import KEM_NAMES, SIG_NAMES, get_suite


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class MicroConfig:
    warmup: int
    iterations: int
    max_seconds_per_op: float
    cpu_window_seconds: float
    kems: tuple[str, ...]
    sigs: tuple[str, ...]


@dataclass(frozen=True)
class HandshakeConfig:
    warmup: int
    iterations: int
    payload_sizes: tuple[int, ...]
    suites: tuple[str, ...]


@dataclass(frozen=True)
class LossSweep:
    hops: int
    losses: tuple[float, ...]
    trials: int
    payload: int
    suites: tuple[str, ...]


@dataclass(frozen=True)
class NetworkConfig:
    trials: int
    coap_block_size: int
    profiles: tuple[LinkProfile, ...]
    loss_sweep: LossSweep


@dataclass(frozen=True)
class DeviceTier:
    name: str
    example: str
    ram_kib: float
    flash_kib: float
    clock_mhz: float | None
    pqm4_impl: str | None
    link: str
    min_level: int
    cpu_mw: float | None = None  # active MCU power, for CPU energy (None = not modelled)


@dataclass(frozen=True)
class DevicesConfig:
    crypto_ram_fraction: float
    max_handshake_seconds: float
    tiers: tuple[DeviceTier, ...]


@dataclass(frozen=True)
class ExperimentConfig:
    backend: str
    seed: int
    micro: MicroConfig
    handshake: HandshakeConfig
    network: NetworkConfig
    devices: DevicesConfig
    source: str


def _require(section: dict[str, Any], key: str, where: str) -> Any:
    if not isinstance(section, dict) or key not in section:
        raise ConfigError(f"missing '{key}' in {where}")
    return section[key]


def _positive(value: Any, name: str) -> Any:
    if value <= 0:
        raise ConfigError(f"{name} must be > 0, got {value}")
    return value


def _micro(raw: dict) -> MicroConfig:
    kems = tuple(_require(raw, "kems", "micro"))
    sigs = tuple(_require(raw, "sigs", "micro"))
    unknown = [n for n in kems if n not in KEM_NAMES] + [n for n in sigs if n not in SIG_NAMES]
    if unknown:
        raise ConfigError(f"unknown algorithms in micro: {unknown}")
    return MicroConfig(int(raw.get("warmup", 5)), _positive(int(raw.get("iterations", 100)), "micro.iterations"),
                       float(raw.get("max_seconds_per_op", 8)), float(raw.get("cpu_window_seconds", 0.25)),
                       kems, sigs)


def _handshake(raw: dict) -> HandshakeConfig:
    suites = tuple(_require(raw, "suites", "handshake"))
    if not suites:
        raise ConfigError("handshake.suites must list at least one suite")
    for spec in suites:
        try:
            get_suite(spec, "auto")
        except (KeyError, ValueError) as exc:
            raise ConfigError(f"bad suite {spec!r}: {exc}") from None
    sizes = tuple(int(_positive(s, "payload size")) for s in _require(raw, "payload_sizes", "handshake"))
    if not sizes:
        raise ConfigError("handshake.payload_sizes must list at least one size")
    return HandshakeConfig(int(raw.get("warmup", 3)), _positive(int(raw.get("iterations", 50)), "handshake.iterations"),
                           sizes, suites)


def _network(raw: dict, suites: tuple[str, ...]) -> NetworkConfig:
    try:
        profiles = tuple(LinkProfile(**p) for p in _require(raw, "profiles", "network"))
    except (TypeError, ValueError) as exc:
        raise ConfigError(f"bad network profile: {exc}") from None
    names = [p.name for p in profiles]
    if len(set(names)) != len(names):
        raise ConfigError("network profile names must be unique")
    sweep_raw = _require(raw, "loss_sweep", "network")
    sweep = LossSweep(int(sweep_raw["hops"]), tuple(float(x) for x in sweep_raw["losses"]),
                      int(sweep_raw["trials"]), int(sweep_raw["payload"]), tuple(sweep_raw["suites"]))
    missing = [s for s in sweep.suites if s not in suites]
    if missing:
        raise ConfigError(f"loss_sweep suites must also be handshake suites: {missing}")
    block = int(raw.get("coap_block_size", 1024))
    if block not in COAP_BLOCK_SIZES:
        raise ConfigError(f"network.coap_block_size must be one of {COAP_BLOCK_SIZES}, got {block}")
    return NetworkConfig(_positive(int(raw.get("trials", 200)), "network.trials"), block, profiles, sweep)


def _devices(raw: dict, profile_names: set[str]) -> DevicesConfig:
    tiers = []
    for t in _require(raw, "tiers", "devices"):
        tier = DeviceTier(t["name"], t.get("example", ""), float(t["ram_kib"]), float(t["flash_kib"]),
                          t.get("clock_mhz"), t.get("pqm4_impl"), t["link"], int(t.get("min_level", 1)),
                          t.get("cpu_mw"))
        if tier.link not in profile_names:
            raise ConfigError(f"tier {tier.name!r} uses unknown link {tier.link!r}")
        if tier.pqm4_impl not in (None, "stack", "speed", "clean"):
            raise ConfigError(f"tier {tier.name!r}: pqm4_impl must be stack, speed, clean or null")
        if (tier.clock_mhz is None) != (tier.pqm4_impl is None):
            raise ConfigError(f"tier {tier.name!r}: set clock_mhz and pqm4_impl together (MCU) or both null (host)")
        tiers.append(tier)
    if not tiers:
        raise ConfigError("devices.tiers must list at least one tier")
    return DevicesConfig(float(raw.get("crypto_ram_fraction", 0.5)), float(raw.get("max_handshake_seconds", 10)),
                         tuple(tiers))


def load_config(path: str | Path) -> ExperimentConfig:
    path = Path(path)
    if not path.is_file():
        raise ConfigError(f"config file not found: {path}")
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    backend = str(raw.get("backend", "auto"))
    if backend not in ("auto", "pqcrypto", "liboqs"):
        raise ConfigError(f"backend must be auto, pqcrypto or liboqs, got {backend!r}")
    micro = _micro(_require(raw, "micro", "config"))
    handshake = _handshake(_require(raw, "handshake", "config"))
    _check_suites_are_measured(handshake.suites, micro)
    network = _network(_require(raw, "network", "config"), handshake.suites)
    devices = _devices(_require(raw, "devices", "config"), {p.name for p in network.profiles})
    return ExperimentConfig(backend, int(raw.get("seed", 0)), micro, handshake, network, devices, str(path))


def _check_suites_are_measured(suites: tuple[str, ...], micro: MicroConfig) -> None:
    """The device guide needs sizes for every suite's algorithms, which come from the micro benchmark."""
    pairs = [tuple(part.strip() for part in spec.split("/")) for spec in suites]
    missing = ({f"{kem} (micro.kems)" for kem, _ in pairs if kem not in micro.kems}
               | {f"{sig} (micro.sigs)" for _, sig in pairs if sig not in micro.sigs})
    if missing:
        raise ConfigError(f"handshake suites use algorithms missing from the micro lists: {sorted(missing)}")
