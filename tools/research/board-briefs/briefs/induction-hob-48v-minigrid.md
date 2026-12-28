# 1 kW induction hob power board running directly from 48 V DC

The solar mini-grids in our study villages distribute 48 V DC, and we would like families to cook on ordinary steel pots without buying a mains inverter first. For the field trial we need the power board of a single-zone hob, one that cooks like the mains hobs people have seen in town.

**Supply.** 44 to 58 V at the hob, through several metres of cable shared with the family's lamps and radio. At 1 kW that is up to 24 A. The bridge would like to pull that current in pulses, which would travel down the village wiring, so please keep switching-frequency ripple on the feeder below 0.5 A rms.

**Coil.** Flat litz coil, already wound. With a steel pot on it, it measures about 30 µH in series with 1.3 ohms near 33 kHz. Bare, it is about 45 µH with almost no resistance. A cook will snatch the pot away at full power, so the load can change from one to the other within a few cycles. The converter must ride through that undamaged, every time.

**Behaviour.** Power is set from 100 W to 1 kW, held within 10 %. Low settings shouldn't be made by switching full power on and off every few seconds, since the lamps would show it. Heating stops within half a second when the pot is lifted and resumes when it returns. Aluminium pots and stray spoons are refused.

**Connections.** Heavy terminals for supply and coil; a short cable to our knob and display panel, which needs 5 V at 100 mA and a serial link; a 48 V fan; thermistors under the glass and in the coil. The household energy controller sends a power limit over isolated RS-485. If it goes quiet, fall back to 300 W.

At this voltage the currents are the difficulty: about 28 A rms circulates through the coil and its capacitors, so ordinary terminals and capacitors run hot. The supply is harmless to touch, but the coil ends are not, at over 200 V peak.

Losses on the board should stay under 50 W at full power, in a closed case at 45 °C with greasy air. The control scheme is yours to choose.
