# Replacement Q-switch driver for an old lamp-pumped Nd:YAG laser

I'm bringing a surplus flashlamp-pumped Nd:YAG laser back to life. The original Q-switch module, a potted brick, arced through internally and the maker is long gone, so I need a new board to drive the Pockels cell.

The cell is KD*P, quarter-wave at about 3.3 kV for 1064 nm, and measures 8 pF. It wants the voltage on while the lamp pumps the rod, which holds the cavity shut, and then a sudden drop to zero to let the pulse out. Sequence for each shot, up to 20 a second:

1. A pre-trigger from the lamp supply arrives 5 ms before the flash. The cell voltage comes up and settles.
2. A second pulse arrives with the flash. A delay starts, set on a front panel knob from 50 to 400 µs.
3. At the end of the delay the cell falls from full voltage to zero in under 10 ns, 10 to 90 %.
4. It stays at zero for at least 5 µs. The voltage stays off until the next pre-trigger, because KD*P degrades if high voltage sits on it continuously.

I need the voltage adjustable from 2.5 to 4 kV and steady within 1 % through the flash. Once it has dropped, it should stay within about 3 % of zero: if it bounces, the cavity partly closes again or I get a second pulse, and the crystal is piezoelectric and rings by itself too.

Both inputs are 5 V logic on BNC. I'd like a BNC output for the scope that marks the high-voltage edge, with jitter between the two under 2 ns. The delay itself only has to repeat to a microsecond. Supply is 24 V DC, 1 A.

The cell hangs on two leads about 50 mm long. No krytrons or thyratrons, please; otherwise how you switch 4 kV is up to you.

The old unit had a habit of misfiring. The lamp takes several hundred amps a short distance away, its ignition pulse is worse, and our own edge is a few hundred volts per nanosecond. None of that may start a delay, cut one short or fire the switch twice.

What caught me out: with this arrangement zero volts means the shutter is *open*. If the high voltage is missing and the lamp fires anyway, the laser still lases. So the safe state isn't just "off". The lamp supply has a permit input, a 24 V, 10 mA loop it checks at the instant of each flash. I want an isolated output that closes that loop only while the board is armed and the cell voltage is really at its set value, so it has to follow every shot, 20 times a second. Arming is a key switch loop, and opening it, or losing the 24 V, must open the permit and bring everything on the board below 50 V within two seconds without any firmware being involved.

It goes in the old module's metal box beside the laser head, so the board can be at most 120 x 80 mm with 35 mm of height above it, cell leads at one short end and everything else at the other. Dry indoor air, some dust, up to 40 °C. I'd like it to survive without potting so it can be repaired.
