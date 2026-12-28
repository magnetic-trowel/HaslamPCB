# Minute-pulse driver for a building of slave clocks

Our museum has up to 30 slave clocks on one two-wire line. The master clock is gone. We need an instrument that replaces it and can be trusted for years.

Each clock advances one minute per DC pulse, and only if the polarity is opposite to the last. One pulse missed, or repeated in the same sense, and every dial is wrong. So a pulse that has started must finish at full voltage even if the mains fails at that instant, and the board must confirm that current really flowed. Dial position and last polarity must survive any outage; afterwards the clocks are stepped forward to the right time at a rate old movements can follow.

- Line: 12, 24 or 48 V, set at installation, 300 mA total, pulse length adjustable from 0.3 to 1 s
- Wiring: up to 200 m of old cable, inductive, possibly shorted, open or earthed somewhere
- Supply: 24 V DC plug-in adapter, 2 A
- Time: Wi-Fi; without it, a few seconds a week

A single earth fault on the line should have no effect, so the output must float. Nearby lightning will find that cable, and the coils kick back after each pulse.

Provide buttons to step and pause the line, a small status display, and a low-voltage relay contact for line faults. It mounts in a DIN rail enclosure.
