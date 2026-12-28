# USB entropy stick, two inspectable noise sources

Purpose: feed raw randomness to an offline laptop that generates long-lived keys. The owner must be able to check it with a cheap 20 MHz scope and a magnifier.

Sources, both running at once:
- Avalanche noise from a reverse-biased junction at a few microamps. Needs 10-30 V, made on board.
- Switched op-amp entropy multiplier, loop gain about 1.8. This one alone must deliver 200 kbit/s of entropy.

The host receives the two streams raw and separately labelled. No whitening on the stick. A dead source must be obvious at the host.

Interface and power: USB-A plug, full speed, 5 V bus only, under 100 mA. Any USB microcontroller with an open toolchain.

Test points: one per source plus ground, reachable by a normal probe. Attaching a 1 Mohm probe must not change the noise. At least 200 mV peak to peak at each.

The real risk: boost ripple, USB frame noise or a phone lying next to the stick gets amplified and passes for randomness, yet an attacker can predict it. Acceptance test: with the junction bias current off and the converter still running, the avalanche test point falls to 1/30 of its normal amplitude or less. Avalanche noise also shrinks when hot, so meet the numbers from 0 to 50 °C.

Mechanical: board no wider than 22 mm, two layers, no potting, all parts identifiable by eye.
