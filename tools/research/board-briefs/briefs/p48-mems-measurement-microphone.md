# Phantom-powered MEMS measurement microphone in a 12 mm tube

An acoustics test rig needs dozens of microphones, and condenser types cost about a thousand euros each. We want our own, built around the Infineon IM73A135 MEMS capsule.

The housing is an earthed aluminium tube, 12 mm outside and 10 mm inside. The capsule must sit centred and flush at the open end, listening straight ahead. A three-pin mini XLR male insert closes the other end. Everything between lives on a strip up to 60 mm long. I'd like strip and tip piece to arrive as one board that we snap apart and solder at a right angle.

It plugs into any studio interface over up to 30 m of cable, and 48 V phantom is its only power. Our electronics should:

- add no more than 1 dB to the capsule's own noise, about 2.8 µV A-weighted
- pass its full 2 V peak differential output without clipping
- keep its own low-frequency corner below 2 Hz. The capsule is already 3 dB down at 20 Hz and I don't want a second slope on top

Unity gain is fine.

Two worries. The capsule tolerates 3 V at most, and people will hot-plug these with phantom on. And labs are full of phones, whose bursts come up the cable and turn into audible buzz at the first transistor junction.

The circuit is yours to choose.
