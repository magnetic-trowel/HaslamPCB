# Remote wire-antenna tuner, 100 W, powered through its coax

**Function.** Sits at the feedpoint of an end-fed random wire, outdoors. Matches the wire to 50 ohm, 3.5 to 29.7 MHz amateur bands. Radio is up to 30 m of coax away; no other cable.

**RF.**
- 100 W SSB/CW, 40 W continuous for digital modes.
- Load: 10 to 2500 ohm resistive part from 3.5 to 14.35 MHz, 10 to 1000 ohm above that. Reactance up to the same size as the resistance.
- Result: SWR 2:1 or better at the coax, 1.5:1 where step size allows. Loss under 0.5 dB, 50 to 1000 ohm.

**Power and control.** 11 to 14 V DC on the coax centre, 500 mA maximum, injected by an existing bias tee at the radio. DC on: arm. Operator then sends a 5 to 15 W carrier; unit tunes within 10 s. DC off: setting must hold indefinitely, and full power is then applied to an unpowered box. Interrupting the DC for under a second selects straight-through. Show progress to the operator as steps in supply current; the shack end has an ammeter.

**Known problems.**
- At the wire side expect 1 kV peak in normal use, more during a bad tune. At the low-impedance end it is 3 A RMS instead. Same parts see both, depending on band.
- On 10 m the whole matching capacitance can be about 20 pF. Everything attached to that node counts, including open relays.
- Relay contacts must never move under more than the tuning carrier. If the operator keys 100 W while armed, refuse to switch.
- Previous unit's processor reset whenever the wire side went high-voltage. It shares the box with the detector, and the coax carries its supply.
- Wire collects static, and storms pass nearby. A direct strike is out of scope.

**Mechanical.** Sealed plastic box, no vents, full sun, -20 to +45 °C outside air. Condensation will happen. Coax SO-239 at the bottom; M5 studs for wire and counterpoise, wire stud well away from the rest. Board up to 200 x 140 mm; 45 mm clear height.

**Open.** Network topology, step count, relay type, inductor construction, tuning algorithm, processor. Hand-wound inductors are acceptable. Radio-side injector is not part of this job.
