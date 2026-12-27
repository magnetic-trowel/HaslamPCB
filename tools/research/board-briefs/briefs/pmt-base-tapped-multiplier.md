# Low-power base for a 38 mm photomultiplier, no resistor divider

**What it is.** A round board that mounts on the back of a photomultiplier socket and makes every electrode voltage locally from 5 V. It goes into a battery-powered gamma spectrometer used on foot for geological survey. The present base is a 10 Mohm resistor chain at 1 kV: 100 mW, all day, whether or not anything is being counted. That is more than the rest of the instrument.

**Tube.** Hamamatsu R580, ten dynodes, 12-pin base, E678-12A socket. Sodium iodide crystal now; a fast plastic scintillator later, with the same board.

**High voltage**
- Photocathode negative, anode at ground potential.
- Total settable from -700 to -1200 V by a 0 to 2.5 V analogue input, 500 V per volt. Zero means off. -1000 V is normal.
- Distribution: two shares from cathode to first dynode, one share for each gap after that, twelve shares in all. About 83 V per share at -1000 V.
- No dissipative chain from end to end. I expect taps on a voltage multiplier; a quiet equivalent is fine. A very high resistance path for sensing is acceptable.
- Tube gain follows the 7th to 8th power of voltage. Total held within 0.1 % over an hour at steady temperature, and within 0.5 % from -10 to 50 °C.

**Load**
- Nothing in the dark. 2 µA average anode current at 20,000 counts per second. 10 µA is the worst case we would run.
- One 3 MeV event is close to 1 nC at the anode, delivered in about a quarter microsecond. The last dynodes must not move by more than 0.1 % during the pulse.
- Gain shift from quiet to 20,000 counts per second: under 1 %.
- If the tube is exposed to daylight with the voltage on, the supply must limit, survive, and recover unaided.

**Input power.** 4.5 to 5.5 V from the instrument's own boost converter. Target 20 mW or less in the dark at -1000 V. Under 1 mW when off.

**Signal.** Anode direct-coupled to a small coaxial connector, 50 ohm cable, terminated in the instrument 300 mm away. Tube rise time is 2.7 ns and the plastic scintillator will use it. With sodium iodide, a 10 keV event is only about half a millivolt into 50 ohms, so everything the converter adds at that connector has to stay under 100 µV peak to peak. That includes bursts from a converter that skips cycles to save power: they look like real events.

If the cable is unplugged with the voltage on, the anode must not charge up and then discharge into the preamplifier at reconnection.

**Mechanical.** Board 50 mm diameter, inside a grounded aluminium tube of 54 mm bore. Socket centred. 25 mm free height behind the board. Signal, 5 V, control and a monitor output (1 V per 1000 V) all leave from the rear face. The cathode pin is next to the first and second dynode pins; the anode pin sits between the ninth and tenth.

**Environment.** Condensing mornings, dust, vibration in a backpack. We can conformal coat. We will not pot: bases get repaired. Leakage or corona at any tap shows up as counts or drift.

**Safety.** Below 50 V everywhere within 30 s of switching off.

**Open.** Converter topology, frequency, how the taps are made, regulation method, layer count, one side or two. No microcontroller needed. Pulse shaping and digitising are elsewhere.
