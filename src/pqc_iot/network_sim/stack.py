"""Byte-exact framing of an application message down the IoT stack: CoAP -> UDP/IPv6 -> 6LoWPAN -> 802.15.4.

Standards used (all numbers below come from them):
* IEEE 802.15.4-2006, 2.4 GHz O-QPSK PHY: 127-byte max frame (aMaxPHYPacketSize), 6-byte PHY header.
* Worst-case MAC overhead of 25 bytes (RFC 4944 s.4: 64-bit addresses, both PAN IDs, FCS) -> 102 bytes
  left for 6LoWPAN. Link-layer security (AES-CCM*, +5..21 B) is not used, as the handshake secures the data.
* RFC 6282 header compression (IPHC + NHC-UDP), RFC 4944 fragmentation: FRAG1 = 4 B, FRAGN = 5 B,
  fragment offsets in 8-byte units, datagram_size measured on the *uncompressed* IPv6 packet.
* IPv6 minimum MTU 1280 B (RFC 8200) is also Contiki-NG's default buffer: anything larger must be split
  by the application -> CoAP block-wise transfer (RFC 7959), each block is its own datagram + ACK.
"""

from __future__ import annotations

from dataclasses import dataclass

MAX_PSDU = 127
PHY_HEADER = 6  # preamble 4 + SFD 1 + PHR 1
MAC_HEADER = 23  # FCF 2 + seq 1 + dst PAN 2 + dst addr 8 + src PAN 2 + src addr 8 (RFC 4944 worst case)
MAC_FCS = 2
IPV6_UDP_UNCOMPRESSED = 48  # 40 + 8
IPHC_UDP_COMPRESSED = 10  # IPHC 2 + inline hop-limit/addr bytes 4 + NHC-UDP 4 (multi-hop, global addresses)
FRAG1_HEADER = 4
FRAGN_HEADER = 5
IPV6_MTU = 1280
COAP_BASE = 4 + 2 + 3 + 1  # header + 2-byte token + Uri-Path option + payload marker
COAP_BLOCK_OPTION = 3
COAP_ACK = 4 + 2  # empty ACK / 2.31 Continue: header + token
MAX_DATAGRAM_PAYLOAD = IPV6_MTU - IPV6_UDP_UNCOMPRESSED  # 1232 B of UDP payload
COAP_BLOCK_SIZES = (16, 32, 64, 128, 256, 512, 1024)


@dataclass(frozen=True)
class FrameFormat:
    max_psdu: int = MAX_PSDU
    mac_overhead: int = MAC_HEADER + MAC_FCS

    @property
    def max_mac_payload(self) -> int:
        return self.max_psdu - self.mac_overhead


DEFAULT_FORMAT = FrameFormat()


def fragment(udp_payload: int, fmt: FrameFormat = DEFAULT_FORMAT) -> list[int]:
    """Return the MAC payload size of every 802.15.4 frame needed for one UDP datagram."""
    if udp_payload < 0:
        raise ValueError("payload must be non-negative")
    if udp_payload > MAX_DATAGRAM_PAYLOAD:
        raise ValueError(f"UDP payload {udp_payload} B exceeds the 1280 B IPv6 MTU; split it into CoAP blocks")
    room = fmt.max_mac_payload
    if IPHC_UDP_COMPRESSED + udp_payload <= room:
        return [IPHC_UDP_COMPRESSED + udp_payload]

    # First fragment: compressed headers + as much payload as fits while keeping the uncompressed
    # offset of the next fragment a multiple of 8.
    first = room - FRAG1_HEADER - IPHC_UDP_COMPRESSED
    first -= (IPV6_UDP_UNCOMPRESSED + first) % 8
    frames = [FRAG1_HEADER + IPHC_UDP_COMPRESSED + first]
    remaining = udp_payload - first
    chunk = ((room - FRAGN_HEADER) // 8) * 8
    while remaining > 0:
        take = min(chunk, remaining)
        frames.append(FRAGN_HEADER + take)
        remaining -= take
    return frames


@dataclass(frozen=True)
class Datagram:
    udp_payload: int
    frames: tuple[int, ...]  # MAC payload bytes per frame

    def psdu_sizes(self, fmt: FrameFormat = DEFAULT_FORMAT) -> list[int]:
        return [f + fmt.mac_overhead for f in self.frames]


def coap_blocks(app_bytes: int, block_size: int = 1024) -> list[int]:
    """Split an application message into CoAP payload blocks (a single block if it fits)."""
    if block_size not in COAP_BLOCK_SIZES:
        raise ValueError(f"CoAP block size must be one of {COAP_BLOCK_SIZES} (RFC 7959)")
    if app_bytes <= block_size:
        return [app_bytes]
    full, rest = divmod(app_bytes, block_size)
    return [block_size] * full + ([rest] if rest else [])


def message_datagrams(app_bytes: int, block_size: int = 1024,
                      fmt: FrameFormat = DEFAULT_FORMAT) -> list[tuple[Datagram, Datagram]]:
    """(request datagram, ACK datagram) pairs needed to deliver one confirmable CoAP message."""
    blocks = coap_blocks(app_bytes, block_size)
    option = COAP_BLOCK_OPTION if len(blocks) > 1 else 0
    pairs = []
    for block in blocks:
        payload = COAP_BASE + option + block
        ack_payload = COAP_ACK + option
        pairs.append((Datagram(payload, tuple(fragment(payload, fmt))),
                      Datagram(ack_payload, tuple(fragment(ack_payload, fmt)))))
    return pairs
