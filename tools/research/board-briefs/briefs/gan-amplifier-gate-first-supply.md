# Gate and drain supply for a 10 W GaN amplifier

Bolts beside a bench RF amplifier built on a CGH40010F. Depletion-mode part: 0 V on the gate means fully on. We have killed three by losing the gate supply first.

**In:** 28 V bench supply, 26 to 30 V, plugged and unplugged live. No other supply.

**Gate out:** -2 to -5 V, set by trimmer, holding within 20 mV. Current is a few milliamps and changes direction with RF drive. Never above 0 V, never below -8 V. Ripple goes straight onto the carrier, so under 1 mV rms.

**Drain out:** switched 28 V, 1 A continuous. The amplifier has 10 uF on this line. Gate, drain and ground leave on one locking connector, so neither can be pulled alone.

**Order:**
- Drain comes on only once the gate is at its setting.
- At switch-off, or if the 28 V input vanishes, the gate stays negative until the drain is below 2 V. A pinched-off amplifier draws almost nothing, so the drain won't fall by itself.
- If the gate rail sags or shorts to ground, the drain switches off at once.
- Drain current above 1.5 A trips it off until the enable is cycled.

**Enable:** 3.3 V logic, off when unconnected. One LED for gate good, one for drain on.

No firmware in the protection path. Air around the board reaches 50 °C, no fan.
