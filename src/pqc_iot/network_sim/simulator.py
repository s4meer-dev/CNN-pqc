"""Monte-Carlo simulation of a handshake crossing a multi-hop, lossy IEEE 802.15.4 mesh.

What is modelled (per frame, per hop):
* unslotted CSMA-CA initial backoff (macMinBE = 3, 320 us unit) + CCA + RX/TX turnaround,
* frame airtime at the link bitrate, link-layer ACK, up to 3 MAC retries (macMaxFrameRetries),
* independent frame loss with probability ``frame_loss`` (interference, collisions, fading),
* route-over forwarding: every hop reassembles the whole 6LoWPAN datagram before forwarding,
* one lost fragment kills the whole datagram -> CoAP retransmits it after ACK_TIMEOUT
  (2 s x U[1, 1.5], doubling, MAX_RETRANSMIT = 4, RFC 7252),
* device radio energy with CC2420 currents (TX 17.4 mA, RX 18.8 mA at 3 V).
Not modelled: hidden-terminal collisions beyond the loss rate, duty-cycled MACs (TSCH/ContikiMAC),
idle listening, lost MAC ACKs (duplicates), and length-dependent loss (every frame - long or short - has
the same loss probability, which slightly *understates* the penalty for PQC's many full-size frames).
These shift absolute numbers but not the classical-vs-PQC ordering.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from pqc_iot.network_sim.stack import DEFAULT_FORMAT, PHY_HEADER, Datagram, FrameFormat, message_datagrams

BASE_BITRATE = 250_000
UNIT_BACKOFF_US = 320.0
CCA_US = 128.0
TURNAROUND_US = 192.0
ACK_WAIT_US = 864.0
LIFS_US = 640.0  # long inter-frame spacing, after frames > aMaxSIFSFrameSize
SIFS_US = 192.0
MAX_SIFS_FRAME = 18
ACK_PSDU = 5
MIN_BE = 3
MAX_FRAME_RETRIES = 3
COAP_ACK_TIMEOUT_S = 2.0
COAP_ACK_RANDOM_FACTOR = 1.5
COAP_MAX_RETRANSMIT = 4
TX_POWER_W = 0.0174 * 3.0
RX_POWER_W = 0.0188 * 3.0


@dataclass(frozen=True)
class LinkProfile:
    name: str
    hops: int = 1
    frame_loss: float = 0.0
    bitrate_bps: int = BASE_BITRATE
    ideal: bool = False  # True = no network cost at all (compute-only baseline)

    def __post_init__(self) -> None:
        if self.hops < 1:
            raise ValueError("hops must be >= 1")
        if not 0.0 <= self.frame_loss < 1.0:
            raise ValueError("frame_loss must be in [0, 1)")
        if self.bitrate_bps <= 0:
            raise ValueError("bitrate must be positive")

    @property
    def scale(self) -> float:
        """MAC timing constants are defined in symbols, so they stretch with slower PHYs."""
        return BASE_BITRATE / self.bitrate_bps

    def airtime_us(self, psdu: int) -> float:
        return (psdu + PHY_HEADER) * 8e6 / self.bitrate_bps


@dataclass
class _Energy:
    tx_us: float = 0.0
    rx_us: float = 0.0
    tx_frames: int = 0

    @property
    def joules(self) -> float:
        return (self.tx_us * TX_POWER_W + self.rx_us * RX_POWER_W) / 1e6


@dataclass
class NetResult:
    success: bool
    time_s: float
    frames_on_air: int  # every transmission attempt on every hop
    device_tx_frames: int
    device_energy_mj: float
    app_bytes: int


class _Sim:
    def __init__(self, link: LinkProfile, rng: np.random.Generator, fmt: FrameFormat) -> None:
        self.link, self.rng, self.fmt = link, rng, fmt
        self.frames_on_air = 0
        self.device = _Energy()

    def _frame(self, psdu: int, sender_is_device: bool, receiver_is_device: bool) -> tuple[bool, float]:
        link, s = self.link, self.link.scale
        t = 0.0
        for _ in range(MAX_FRAME_RETRIES + 1):
            backoff = self.rng.integers(0, 2 ** MIN_BE) * UNIT_BACKOFF_US * s
            air = link.airtime_us(psdu)
            t += backoff + (CCA_US + TURNAROUND_US) * s + air
            self.frames_on_air += 1
            if sender_is_device:
                self.device.tx_frames += 1
                self.device.tx_us += air
                self.device.rx_us += CCA_US * s
            if self.rng.random() >= link.frame_loss:
                ack = TURNAROUND_US * s + link.airtime_us(ACK_PSDU)
                gap = SIFS_US if psdu <= MAX_SIFS_FRAME else LIFS_US
                t += ack + gap * s
                if sender_is_device:
                    self.device.rx_us += ack
                if receiver_is_device:
                    self.device.rx_us += air
                    self.device.tx_us += link.airtime_us(ACK_PSDU)
                return True, t
            t += ACK_WAIT_US * s
            if sender_is_device:
                self.device.rx_us += ACK_WAIT_US * s
        return False, t

    def _datagram(self, dgram: Datagram, upstream: bool) -> tuple[bool, float]:
        """Send one datagram over every hop; device is hop 0 upstream, the last hop downstream."""
        hops = self.link.hops
        total = 0.0
        for hop in range(hops):
            sender_dev = upstream and hop == 0
            receiver_dev = (not upstream) and hop == hops - 1
            for psdu in dgram.psdu_sizes(self.fmt):
                ok, t = self._frame(psdu, sender_dev, receiver_dev)
                total += t
                if not ok:
                    return False, total
        return True, total

    def message(self, app_bytes: int, upstream: bool, block_size: int) -> tuple[bool, float]:
        elapsed = 0.0
        for request, ack in message_datagrams(app_bytes, block_size, self.fmt):
            delivered = False
            for attempt in range(COAP_MAX_RETRANSMIT + 1):
                ok, t_req = self._datagram(request, upstream)
                ok_ack, t_ack = self._datagram(ack, not upstream) if ok else (False, 0.0)
                if ok and ok_ack:
                    elapsed += t_req + t_ack
                    delivered = True
                    break
                timeout = COAP_ACK_TIMEOUT_S * 1e6 * self.rng.uniform(1.0, COAP_ACK_RANDOM_FACTOR) * 2 ** attempt
                elapsed += max(timeout, t_req + t_ack)
            if not delivered:
                return False, elapsed
        return True, elapsed


def simulate_handshake(flights: list[tuple[int, bool]], link: LinkProfile, rng: np.random.Generator,
                       block_size: int = 1024, fmt: FrameFormat = DEFAULT_FORMAT) -> NetResult:
    """Simulate a sequence of (app_bytes, sent_by_device) flights; returns network-only cost."""
    app_bytes = sum(size for size, _ in flights)
    if link.ideal:
        return NetResult(True, 0.0, 0, 0, 0.0, app_bytes)
    sim = _Sim(link, rng, fmt)
    elapsed_us = 0.0
    for size, from_device in flights:
        ok, t = sim.message(size, from_device, block_size)
        elapsed_us += t
        if not ok:
            return NetResult(False, elapsed_us / 1e6, sim.frames_on_air, sim.device.tx_frames,
                             sim.device.joules * 1e3, app_bytes)
    return NetResult(True, elapsed_us / 1e6, sim.frames_on_air, sim.device.tx_frames,
                     sim.device.joules * 1e3, app_bytes)
