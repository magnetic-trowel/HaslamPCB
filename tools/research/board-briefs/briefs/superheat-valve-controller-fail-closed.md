# Superheat controller for rebuilt heat pumps

**Purpose.** A scrapped heat pump is often sound, but its factory controller or matching indoor half is lost. This board, for people reviving them, runs the refrigerant side: it reads the suction conditions, positions the electronic expansion valve, and sets compressor speed.

**Sensors**
- Two pressure transducers, 0.5 to 4.5 V ratiometric on a 5 V supply, about 10 mA each
- Six 10 k NTC thermistors, -30 to 120 °C
- Leads up to 5 m, in the same trunking as the contactor and compressor wiring

Superheat is suction pipe temperature minus the boiling point worked out from suction pressure. We hold it around 5 K. Too little sends liquid into the compressor. The board may contribute 0.3 K error at most near 0 °C. On propane with a 10 bar transducer, 1 K of boiling point is only about 60 mV. Sensor tolerance is trimmed at commissioning.

**Outputs**
- Valve: 12 V unipolar stepper, five or six wires, about 50 ohm a winding, 480 half steps at 31 per second. Once it stops, hold the coil 30 ms to 1 s, then release it.
- Three external contactors (compressor, fan, pump), 24 V DC coils, 250 mA each
- RS-485 to the compressor inverter, up to 10 m

**Losing power.** The valve gives no position feedback and stays where it stops. Left open, it lets liquid collect in the evaporator, and the next start sends it to the compressor. So when the supply fails at any moment, the board must drop the contactors and drive the valve fully shut on its own stored energy. That means about 17 seconds at roughly 5 W, including overtravel. No battery that needs replacing. The compressor may not restart until the valve has been re-homed and that energy is available again.

**Safety chain.** High-pressure and low-pressure switches, both normally closed, must drop the compressor contactor without firmware. A hung processor must have the same effect.

**Supply and housing.** 24 V DC, 2.5 A, from a DIN-rail supply. The box is outdoors, away from the refrigerant circuit, -20 to 55 °C.

Commissioning is by USB from a laptop. Processor, storage and converters are open. Mains switching, fan speed control and bipolar valves are out of scope.
