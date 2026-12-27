# Pulsed switch and arc cut-off for a small sputtering cathode

This board goes between an existing DC supply and a home-built 75 mm magnetron cathode for coating mirrors. The supply is adjustable to 800 V, 500 mA average, and its positive side is tied to the earthed vacuum chamber, so the cathode and the line we interrupt sit at up to -800 V.

Normal operation is a glow at 300 to 600 V. Pulse it at 5 to 40 kHz, 50 to 95 % on-time, with up to 1 A during the pulse. The off periods let charge bleed from oxide patches on the target, where most arcs start.

In an arc the cathode collapses to tens of volts in nanoseconds, and everything upstream feeds it. The supply has 2 µF across its output: 0.64 J at 800 V, enough to spit molten droplets. I want the current interrupted within 2 µs of the collapse and less than 1 mJ delivered to the arc. The output lead is 1.5 m of coax, about 150 pF, and the cathode adds about 100 pF.

The difficulty is telling an arc from an ordinary pulse. Every turn-on charges that capacitance, and every edge is several hundred volts beside a microsecond decision. False trips cost deposition rate; misses cost the mirror.

After an arc, wait an adjustable 20 to 200 µs and restart. If arcs keep recurring, latch off. An open interlock loop (chamber lid and vacuum switch, 24 V) must stop the output without firmware.

A PC sets frequency, on-time and thresholds over USB, and reads average voltage and current to 2 % plus the arc count, at up to 1,000 arcs per second. The PC side and interlock must be safely isolated from the cathode circuit, and the chamber earth jumps during an arc. Housekeeping power is 24 V DC, 1 A.

It lives in an earthed metal box with a heatsink on one wall, no fan, high voltage at one end and low voltage at the other. Leave real voltage margin on the switch. Nothing on the board may still be charged 10 s after the supply is off; the supply has its own bleeder.

Switch technology, clamping, sensing and controller are open. Reverse pulsing isn't needed.
