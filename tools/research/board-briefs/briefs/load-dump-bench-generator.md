# Load-dump pulse generator for pre-testing 12 V vehicle accessories

**Why we need it.** We design dashcam supplies, USB chargers and trailer-light modules. Two products failed load dump at the test house this year, and each trip cost a week and a fee. We want to run the pulse on our own bench. It needn't be accredited, but what survives here should survive there.

**What it must produce.** The classic alternator pulse: the supply climbs from 13.5 V to a peak in 5 to 10 ms, then decays exponentially.

| Setting | Range |
|---|---|
| Open-circuit peak, from ground | 35 to 100 V |
| Apparent source resistance | 1 to 4 ohm |
| Duration, open circuit, to 10 % of the rise | 40 to 400 ms |

The low peaks imitate alternators with internal clamping, so there we also need the flat-topped version: a taller pulse clipped at the set peak. Into a matched load, peak and duration should both halve, as in the ISO 7637-2 calibration. Peak within 10 % and duration within 20 % is good enough.

**The difficulty.** Source resistance matters as much as voltage, because it decides how much energy the product's suppressor has to swallow. At 100 V behind 1 ohm, a matched load takes 50 A and 2.5 kW at the peak, and about 130 J over the longest pulse. A product that clamps at 35 V draws 65 A. We don't want a cabinet of power resistors and a different capacitor bank for each setting, so we expect a switching stage that imitates it up to about 1 kHz. Two volts of ripple is acceptable.

Feedback signals of a few volts will sit beside a node swinging more than 100 V at tens of amps.

**Connections**
- 24 V, 5 A bench supply in. This runs the board and charges the energy store. One shot a minute suffices.
- 13.5 V, 10 A from a second supply, which feeds the product continuously. The pulse must neither push current back into that supply nor leave a gap when it ends.
- Product output on heavy screw terminals, with up to 1 m of cable.
- Two BNC outputs for a scope: voltage and current, scaled so 100 V and 100 A stay under 5 V.
- USB to a PC for settings and logging, isolated from everything else, because products get grounded in odd ways.

**When it goes wrong.** Products will fail short in the middle of a pulse. The generator has to cut off undamaged and record it. If its own switch fails short, the whole energy store must not empty into the product and the cable.

**Safety.** The store holds a few hundred joules at a voltage that can kill. Charging needs a closed lid switch and a deliberate arm action, and firing is a separate physical button; software alone may do neither. Opening the lid, pressing the external stop or losing power brings the store below 60 V within 10 seconds. A firmware-free lamp shows it is charged.

**Mechanical.** Ventilated bench enclosure, indoors, 10 to 35 °C. Board up to 220 x 160 mm. The storage capacitors and main inductor can be on the board or bolted beside it on terminals, whichever is sounder.

**Up to you.** Store voltage and size, power stage and number of phases, the control method (analogue, digital or mixed), charger and controller. 24 V truck pulses, cranking dips and the fast ignition transients are out of scope.
