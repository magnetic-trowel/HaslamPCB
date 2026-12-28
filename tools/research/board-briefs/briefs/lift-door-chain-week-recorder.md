# Recorder for intermittent opens in a lift safety chain

Hi,

**The problem**

An older lift stops at random, then runs perfectly while the mechanic is standing there. Usually one of dozens of door contacts in the series safety chain has bounced open for a few milliseconds. I want a box to hang on eight points along the chain, leave for a week, and collect with an answer: which section opened first, when, and for how long.

**What it connects to**

Eight taps on 4 mm shrouded test sockets, arranged as two groups of four, each with its own return socket. On some lifts the landing-door section runs from a different supply than the rest, so the groups can't share a return. Chains we meet run from 24 V DC to 230 V AC, including full-wave rectified DC that was never smoothed. No selector switch, please.

**The rule that comes first**

This box watches a safety circuit. It must never feed it, load it noticeably or bridge a contact. I want under 100 µA per tap at 230 V AC, and still under 0.5 mA between any two sockets, or from a socket to anything else, after any single part has failed short or open. The USB port, card and battery have to be safe to touch while the taps are live. Assume 230 V mains in a fixed installation (overvoltage category III), with dirt and brake dust.

**What it has to catch**

- On smooth DC, any opening of 1 ms or more.
- On AC or unsmoothed DC, any opening of 3 ms or more wherever it falls in the cycle. A shorter one that hides in a zero crossing may be missed, but a zero crossing must never be reported as an opening.
- The order in which taps dropped, resolved to 0.2 ms across all eight, unless a zero crossing hides the edge.

Every door cycle opens the chain legitimately, perhaps 2,000 times a day. Log all of those with a timestamp, but keep the waveforms, a couple of hundred milliseconds either side, only for the short or odd ones. Use a removable card. The clock should stay within 10 s over the week to match the controller's fault list.

**Power**

There is often no socket nearby, and I don't want a mains adapter tying the box to earth. So it needs ten days on a rechargeable pack that fits inside, about 24 Wh, charged over USB-C. That leaves roughly 100 mW on average for everything, including the live side.

**What bit us last time**

We tried a data logger with ordinary high-impedance inputs. When two contacts were open, the wire between them floated, picked up mains, and read as healthy. These controllers also switch with relays and contactors, and every arc put false events in the log. I'd rather it marked a reading "uncertain" than guessed.

**The practical side**

It sits in a controller cabinet or on a car roof, 0 to 50 °C, in a plastic case about the size of a paperback. All chain sockets go on one end, with USB and the card at the other. One start button, and lights to show each tap is seeing voltage before the mechanic leaves.

Processor, isolation method, where signals are digitised and battery type are yours to choose. If the leads need fuses, tell me whether they belong on the board or in the probes.

Cheers
