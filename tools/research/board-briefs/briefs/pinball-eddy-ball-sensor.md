# Replacement eddy sensor board for 1990s pinball, self-adjusting

**Problem.** Several 1990s pinball machines detect the steel ball through the wood with a small coil under the playfield and a separate driver board. Its trim pot is turned until the LED lights, then backed off until it just goes out. Vibration and age move it. The game sees phantom balls or misses real ones.

**Wanted.** A drop-in driver board with no pot. It works with the coil already in the machine, sets its own threshold and closes one switch in the game's matrix when a ball passes. Owners fit it with a screwdriver and will not run software.

**Coil side**
- Existing remote coil on a two-wire lead, up to 60 cm, unshielded.
- Coils differ between games and I have no data sheets. Accept 100 µH to 2 mH with up to 20 ohms of winding resistance, without changing parts.
- Ball is 27 mm steel. Sensing gap is 12 to 16 mm of plywood plus clearcoat. At the far end, expect well under 1 % change in inductance.
- Steel brackets near the coil can shift the reading more than the ball does.
- A fast ball is over the coil for about 10 ms. Decide within 5 ms.

**Learning**
- Drift with temperature (15 to 50 °C under there) must be followed.
- A ball sitting on the coil for ten minutes must not be learned as background.
- The game may be switched on with a ball already on the coil. It still has to report it.
- One "learn with no ball" button is acceptable. The result survives power-off.

**Matrix side**
- The output replaces one switch at a row/column crossing. Neither wire is ground. Columns are pulsed low in turn, rows are pulled up to about 12 V, with about 2 ms per column in a 16 ms scan.
- It must look like a switch in series with a diode: under 1.5 V drop at 20 mA, below 10 µA when open, no current in the wrong direction. Anything that ties a row or column to the board's supply makes phantom switches.
- A 10 ms ball pulse is shorter than one scan. Hold the closure for at least 50 ms, or as long as the ball stays, then release cleanly so two balls 150 ms apart count as two.
- With the board unpowered or in reset, the switch is open.

**Power and noise**
- +12 V from the game, 9 to 16 V with lamp ripple on it. Budget 50 mA.
- Flipper and bumper solenoids run at 50 to 70 V in the same harness as the coil lead. Their switch-off spikes must not damage the input or register as a ball, not even once a night.
- Two of these boards may have coils 10 cm apart.

**Mechanical**
- 50 x 40 mm at most, two wood-screw holes, underside of the playfield, constant hammering.
- Two connectors only: coil on one, 12 V, ground and the two matrix wires on the other. 2.54 mm locking headers. They must not be interchangeable. I make the adapter leads; the pinout is yours.
- LED visible from below: on while a ball is seen, a distinct blink for coil open or shorted.

**Open.** Sensing method, processor, output device, regulator. Two layers, machine-placed except the connectors.

**Not included.** The coil. One game also has a ceramic ball; it must not register.
