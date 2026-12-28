# Floating 3 kV switch module, stackable

**Purpose.** We make ion mobility spectrometers and need to pulse ion gates and drift tubes already at high voltage. This module is a single solid-state switch with two floating terminals. Two make a push-pull stage; three in series switch 9 kV.

**Switch side**
- Blocks 3 kV, unidirectional. Both terminals may sit anywhere within ±10 kV of earth.
- Load is a grid and its lead, about 30 pF, plus under 50 mA steady. Turn-on edge 25 ns or faster (10-90 %).
- On for microseconds or for days. 1 kHz continuous, with 100 ms bursts at 10 kHz.
- Off whenever light or power is missing, including during power-up.

**Command.** Light on means on, through 1 mm plastic fibre (650 nm, snap-in connector). Delay under 100 ns and, more importantly, within 10 ns from module to module; a one-off trim is fine, selecting parts is not. In a series stack the last one on briefly carries its neighbours' voltage and has to survive it.

**Power.** 12 V ±10 %, under 2.5 W, earth-referenced. Gate power has to cross to the floating side; we lean towards air-coupled coils, since a core or converter module adds capacitance. The gate supply must stay within limits despite normal assembly tolerances.

**The hard parts**
- The floating side moves at about 100 V per nanosecond, so each picofarad to the earthed side carries 0.1 A. Two flat coils either side of an ordinary board can reach 30 pF. We want under 5 pF in total, and no false switching when a neighbour fires.
- Insulation from the 12 V side to the floating side is tested at 12 kV DC for one minute, with leakage under 100 nA. Indoors, clean and dry. Slots, coating or potting are all fine; tell us which you assumed.
- Neighbours in a stack differ by up to 3 kV.

**Mechanical.** 160 x 60 mm maximum; modules stack face to face at 30 mm pitch. Low-voltage connector at one short end, the two HV terminals at the other, arranged so a short link joins neighbours. The fibre arrives from the low-voltage end but may plug in anywhere on the board.

Power link and switching devices are your choice.
