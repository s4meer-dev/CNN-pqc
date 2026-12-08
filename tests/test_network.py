"""Layer B: byte-exact 6LoWPAN/CoAP framing and the 802.15.4 Monte-Carlo simulator."""

import numpy as np
import pytest

from pqc_iot.network_sim import (LinkProfile, Trace, coap_blocks, fragment, message_datagrams,
                                 simulate_handshake)
from pqc_iot.network_sim.stack import (FRAG1_HEADER, FRAGN_HEADER, IPHC_UDP_COMPRESSED, IPV6_UDP_UNCOMPRESSED,
                                       MAX_DATAGRAM_PAYLOAD, FrameFormat)

ROOM = FrameFormat().max_mac_payload  # 102 bytes


def test_mac_payload_room_matches_802154_with_long_addresses():
    assert ROOM == 127 - 25


@pytest.mark.parametrize("payload,frames", [(0, 1), (64, 1), (ROOM - IPHC_UDP_COMPRESSED, 1),
                                            (ROOM - IPHC_UDP_COMPRESSED + 1, 2), (1037, 11)])
def test_fragment_counts(payload, frames):
    assert len(fragment(payload)) == frames


@pytest.mark.parametrize("payload", [93, 500, 1000, MAX_DATAGRAM_PAYLOAD])
def test_fragments_fit_frames_and_respect_8_byte_offsets(payload):
    frames = fragment(payload)
    assert all(f <= ROOM for f in frames)
    carried = frames[0] - FRAG1_HEADER - IPHC_UDP_COMPRESSED
    assert (IPV6_UDP_UNCOMPRESSED + carried) % 8 == 0
    for f in frames[1:-1]:
        assert (f - FRAGN_HEADER) % 8 == 0
    carried += sum(f - FRAGN_HEADER for f in frames[1:])
    assert carried == payload


def test_datagram_above_ipv6_mtu_is_rejected():
    with pytest.raises(ValueError, match="CoAP blocks"):
        fragment(MAX_DATAGRAM_PAYLOAD + 1)
    with pytest.raises(ValueError):
        fragment(-1)


def test_coap_blockwise_split():
    assert coap_blocks(300) == [300]
    assert coap_blocks(2420) == [1024, 1024, 372]
    assert coap_blocks(2048) == [1024, 1024]
    assert coap_blocks(2420, block_size=512) == [512] * 4 + [372]
    with pytest.raises(ValueError):
        coap_blocks(100, block_size=1000)


def test_every_block_is_acknowledged():
    pairs = message_datagrams(7000)
    assert len(pairs) == 7
    assert all(len(ack.frames) == 1 for _, ack in pairs)


def test_lossless_single_hop_frame_count_is_exact():
    flights = [(34, True), (7000, False), (7028, True)]
    expected = sum(len(r.frames) + len(a.frames) for size, _ in flights for r, a in message_datagrams(size))
    res = simulate_handshake(flights, LinkProfile("clean"), np.random.default_rng(0))
    assert res.success and res.frames_on_air == expected
    assert res.app_bytes == 14062


def test_more_hops_cost_proportionally_more_frames():
    flights = [(34, True), (306, False), (366, True)]
    one = simulate_handshake(flights, LinkProfile("a", hops=1), np.random.default_rng(1))
    three = simulate_handshake(flights, LinkProfile("b", hops=3), np.random.default_rng(1))
    assert three.frames_on_air == 3 * one.frames_on_air
    assert three.time_s > 2.5 * one.time_s


def test_bigger_handshake_costs_more_time_and_energy():
    link, rng = LinkProfile("m", hops=3, frame_loss=0.02), np.random.default_rng(3)
    small = simulate_handshake([(34, True), (306, False), (366, True)], link, rng)
    big = simulate_handshake([(34, True), (7000, False), (7028, True)], link, rng)
    assert big.time_s > 10 * small.time_s
    assert big.device_energy_mj > 10 * small.device_energy_mj


def test_loss_increases_median_frames():
    flights = [(34, True), (7000, False), (7028, True)]

    def median_frames(loss):
        rng = np.random.default_rng(5)
        return np.median([simulate_handshake(flights, LinkProfile("x", 3, loss), rng).frames_on_air
                          for _ in range(30)])

    assert median_frames(0.0) < median_frames(0.1) < median_frames(0.3)


def test_simulation_is_reproducible_with_a_seed():
    flights, link = [(34, True), (7000, False), (7028, True)], LinkProfile("x", 3, 0.2)
    a = simulate_handshake(flights, link, np.random.default_rng(42))
    b = simulate_handshake(flights, link, np.random.default_rng(42))
    assert a == b


def test_ideal_profile_has_no_network_cost():
    res = simulate_handshake([(34, True), (7000, False)], LinkProfile("ideal", ideal=True), np.random.default_rng())
    assert res.success and res.time_s == 0 and res.frames_on_air == 0


def test_hopeless_link_reports_failure():
    res = simulate_handshake([(5000, True)], LinkProfile("x", 3, 0.95), np.random.default_rng(0))
    assert not res.success


@pytest.mark.parametrize("kwargs", [{"hops": 0}, {"frame_loss": 1.0}, {"frame_loss": -0.1}, {"bitrate_bps": 0}])
def test_invalid_profiles_are_rejected(kwargs):
    with pytest.raises(ValueError):
        LinkProfile("bad", **kwargs)


def test_slower_radio_takes_longer():
    flights = [(34, True), (306, False), (366, True)]
    fast = simulate_handshake(flights, LinkProfile("f"), np.random.default_rng(9))
    slow = simulate_handshake(flights, LinkProfile("s", bitrate_bps=50_000), np.random.default_rng(9))
    assert slow.time_s > 4 * fast.time_s


def _traced(flights, link, seed):
    trace = Trace([], [], [])
    return simulate_handshake(flights, link, np.random.default_rng(seed), trace=trace), trace


def test_tracing_never_changes_the_result():
    flights = [(34, True), (7000, False), (7028, True)]
    for loss in (0.0, 0.1, 0.3):
        link = LinkProfile("x", hops=3, frame_loss=loss)
        plain = simulate_handshake(flights, link, np.random.default_rng(5))
        traced, trace = _traced(flights, link, 5)
        assert traced == plain
        assert len(trace.frames) == traced.frames_on_air


def test_trace_follows_the_route_and_the_clock():
    flights = [(34, True), (7000, False)]
    res, trace = _traced(flights, LinkProfile("x", hops=3), 2)
    hello = [f for f in trace.frames if f.flight == 0 and not f.coap_ack]
    reply = [f for f in trace.frames if f.flight == 1 and not f.coap_ack]
    assert [(f.from_node, f.to_node) for f in hello] == [(0, 1), (1, 2), (2, 3)]  # device -> gateway
    assert reply[0].from_node == 3 and reply[-1].to_node == 0  # gateway -> device
    starts = [f.tx_start_us for f in trace.frames]
    assert starts == sorted(starts) and all(f.tx_end_us > f.tx_start_us for f in trace.frames)
    assert trace.frames[-1].tx_end_us <= res.time_s * 1e6 + 1e-6
    assert [round(a) for a, _, _ in trace.flight_spans] == [0, round(trace.flight_spans[0][1])]
    assert all(ok for _, _, ok in trace.flight_spans)


def test_trace_records_coap_retries_on_a_bad_link():
    res, trace = _traced([(5000, True)], LinkProfile("x", 3, 0.4), 0)
    assert trace.retries and any(not f.delivered for f in trace.frames)
    assert all(r.resend_at_us > r.failed_at_us for r in trace.retries)
    assert trace.flight_spans[-1][2] == res.success
