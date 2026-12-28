# Bolt-on load-dump absorber for a 12 V boat alternator

A potted module that bolts to the back of a 12 V alternator of up to 120 A, between the B+ stud and the case. When a lithium bank's BMS disconnects under charge, the alternator's field takes up to 0.4 s to die away and the stud can go past 100 V, which kills the rectifier. This module has to catch that, every time, with no outside supply and no firmware.

**Electrical**
- Do nothing at all up to 15.5 V, hot or cold. Draw under 1 mA there; it stays connected all winter.
- Hold the stud below 32 V, measured at the stud, from full output with nothing else connected.
- Expect 120 A at the start, falling roughly to zero in 0.4 s. Held at 20 to 28 V, that is about 500 to 700 J.
- Take five such events one minute apart, starting hot, and hundreds over its life. The product we're replacing can be destroyed by one bad spike.
- Clamping and shorting the machine are both acceptable. Either way it must let go cleanly, without chattering, and be ready for the BMS to reclose.

**The part that worries us**
- Often the battery is still connected: a start battery on the same stud, or a failed regulator pushing the whole bank slowly past 16 V. A bank can deliver thousands of amps into anything that shorts it, and can hold a clamp on until it burns. Neither may lead to fire.
- If any one power device fails shorted, it must come off the live stud by itself, and the rest should keep working.

**Health**
- A light visible through the potting, or on a short lead, that tells the owner whether protection is intact. A blown module must not look like a good one.

**Mechanical**
- One board, at most 80 x 60 mm and 30 mm deep potted.
- Ring terminal or direct M8 fixing to B+; short heavy lead to the case or negative stud, since spacing varies.
- Board surroundings reach 100 °C against the alternator, with engine vibration, salt and oil.

Method, device count and copper weight are yours. 24 V versions are out of scope.
