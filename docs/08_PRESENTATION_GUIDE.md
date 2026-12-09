# Presentation Guide

How to show this project to faculty in about 6 minutes.

## Before you walk in

1. Double-click **`start_demo.bat`** in the project folder. The page opens by itself.
2. Check the top bar says **Live on this computer**.
3. Press **F** for full screen.
4. Do one full run through, then press **Home** and refresh the page (F5) so it starts clean.

No internet is needed. Without it the page uses a built-in Windows font.

## Controls

One button drives everything: **right arrow** or your clicker's "next". On the interactive slides (keys,
race, bad signal) the first press runs the demo. On the race and bad-signal slides, pressing again while
it is still playing jumps to the result; press once more to move on. If a demo cannot run, "next" simply
moves on.

| Key | Does |
| :--- | :--- |
| Right arrow, Page Down, Space | Next (runs the demo first on interactive slides) |
| Left arrow, Page Up | Back |
| Home / End | First / last slide |
| F | Full screen |

## What to say, slide by slide

**1. Start.** "Our question: can a tiny sensor survive the quantum computer? The thin white stream is
today's security. The thick orange one is the quantum-safe kind. That difference is the whole story."

**2. The problem.** "Every smart device sets up a secret channel before sending data. A large quantum
computer could break the maths behind today's channels. No such machine exists yet, but someone can
record data now and open it later. NIST standardised new quantum-safe algorithms in 2024. Can small
devices afford them?"

**3. Real keys** (press next to make them). "These are real keys made on this laptop just now. Press
*Make new keys* and every byte changes. Today's key and signature are 129 bytes. The quantum-safe ones
are over 3,000 bytes, and they are still made in a split second."

**4. Live race** (press next to start). "A sensor opens a secure channel to a gateway across the
building, once with each lock. Every square is one radio packet. Red squares got lost and were sent
again." When it finishes, read the sentence at the bottom. Then ask: *"What if the sensor is further
away, or the signal is bad?"* and click **Far away** or **Noisy**. The race replays immediately.

**5. Why.** "The maths is not the problem: about a millisecond either way. The problem is size. A
low-power radio carries at most 127 bytes per packet, so 20 times more data means many more packets."

**6. Bad signal** (press next to play). "As more packets get lost, today's lock barely notices. The
quantum-safe one slows from about 3 seconds to about 17."

**7. Devices.** "A smart lock or a hub can use it today. The very smallest sensors, with 10 KB of
memory, cannot fit the full version yet."

**8. Our answer.** "Small devices can be quantum-safe. The price is paid on the radio, not in the
processor." Open **All results** if anyone wants the full numbers.

The numbers above come from the current study run. If you rerun the study, the slides update by
themselves; re-read them before presenting.

## Questions faculty are likely to ask

**Is this real or just an animation?**
The cryptography is real: keys, signatures and encryption run on this laptop during each demo. The radio
network is a simulator (IEEE 802.15.4, 6LoWPAN, CoAP), because we do not have a physical sensor mesh.
The animation only replays what the simulator recorded. See `docs/07_IMPLEMENTATION_NOTES.md`.

**Why a simulator and not Cooja or real hardware?**
It is seeded (repeatable), runs thousands of trials in seconds, and its frame arithmetic is unit tested.
It does not model duty-cycled radios or loss that depends on packet length, so treat absolute times as
estimates; the comparison between the two locks is the robust part.

**The timings were measured on a laptop. What about a real sensor chip?**
For microcontrollers we use published pqm4 measurements on a real ARM Cortex-M4. On a 64 MHz chip the
quantum-safe maths is about 0.1 s, still small next to about 3.4 s on the radio.

**Which algorithms are these?**
Today's: ECDH and ECDSA (elliptic curves). Quantum-safe: ML-KEM (FIPS 203) for key sharing and ML-DSA
(FIPS 204) for signatures. "Standard / Strong / Maximum" are the 128, 192 and 256-bit security levels.

**Is quantum-safe proven unbreakable?**
No. No practical attack is known, classical or quantum. That is why a hybrid (classical plus
post-quantum) is often used during the transition; its results are on **All results**.

**What would you do next?**
Measure on real hardware, cut the bytes (certificate compression or pre-shared keys), and test other
signature schemes with smaller signatures.

## If something goes wrong

| Problem | Fix |
| :--- | :--- |
| "Could not run the race" | The server window was closed. Run `start_demo.bat` again and refresh. |
| `start_demo.bat` says the port is in use | A server is already running. Just open <http://127.0.0.1:8765>. |
| This laptop cannot be used | Open the online copy (recorded runs) on another computer; sign in first. |
