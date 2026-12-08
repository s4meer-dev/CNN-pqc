# `network_sim/` — Virtual IoT Network (Layer B)

What a handshake's bytes cost on a low-power mesh, without buying hardware.

```mermaid
flowchart LR
    B["Exact handshake bytes from Layer A"] --> C["CoAP blocks (max 1024 B)"]
    C --> L["6LoWPAN fragments (102 B per frame)"]
    L --> R["802.15.4 radio: CSMA, ACKs, retries, loss, hops"]
    R --> O["time, frames, device energy, success"]
```

| File | Models |
| :--- | :--- |
| `stack.py` | Byte-exact framing: CoAP (RFC 7252/7959) → compressed IPv6/UDP (RFC 6282) → 6LoWPAN fragments (RFC 4944) → 802.15.4 frames |
| `simulator.py` | Monte-Carlo timing per frame and hop: CSMA backoff, airtime at 250 kbit/s, MAC ACK + 3 retries, CoAP retransmission timers, CC2420 radio energy |

Every run is seeded and reproducible. Why this replaces Cooja, and what is not modelled: [docs/07 §5](../../../docs/07_IMPLEMENTATION_NOTES.md).
