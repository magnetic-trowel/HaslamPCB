# Impressed-current corrosion controller for small steel and aluminium boats

One box, fitted in the engine space of a 9 to 15 m metal boat. It replaces most of the yearly zincs by driving inert hull anodes and holding the hull at a set potential in salt water.

**Connections**

| Item | Limits |
|---|---|
| Boat supply | 12 or 24 V battery, 9 to 32 V, engine cranking and alternator transients |
| Anodes, two | platinised titanium, 0 to 2.5 A each, 10 m cables |
| Hull power return | one heavy cable to a hull stud, up to 5 A |
| Hull sense | separate thin wire to its own stud |
| Reference electrodes, two | silver/silver chloride, immersed, 10 m screened cable |
| Lamp panel | four LEDs: under, protected, over, fault; 5 m cable |
| Service port | USB-C, to read the log and change settings |

**Control.** The target is adjustable from -0.80 to -1.10 V, hull against silver chloride. Steel normally sits near -0.90 V. Aluminium has a narrower window, about -0.95 to -1.10 V, and beyond that the alkali made at the surface attacks the metal itself. Overshoot is worse than slowness; the hull takes minutes to respond. Total measuring error should be under 5 mV with full anode current flowing, including the electrode cable but not the electrode itself.

**What makes it awkward**

- The electrodes can only be read, not loaded. Keep input current under 10 nA.
- Amps and millivolts share the same steel and the same seawater. A few millivolts lost in the return cable or its stud look exactly like a change in corrosion.
- Titanium anodes are destroyed above about 8 V in seawater, whatever the current. That ceiling must hold even when the controller has failed. Ripple shortens the life of the platinum too: under 100 mV RMS, please.
- Many metal boats deliberately keep battery negative off the hull. Ours has to connect to the hull to work, and must not become the wire that ties the two together. Think of the USB port too, with a laptop on shore power.

**Faults.** The dangerous failure is a reference that is dry, unplugged, broken or shorted to the hull, because a simple controller answers it with full current. Here it must stop the current. The second electrode is there to check the first; if they disagree by more than 20 mV, warn. An open anode cable, a shorted anode or a hung processor must also end in zero current and a fault lamp.

**Energy.** On a mooring there may be only a small solar panel. A sound hull needs 0.3 to 1 A at 3 to 5 V, so efficiency matters most there. The electronics should take less than 10 mA from a 12 V battery besides the anode power, lamps out. Stop below an adjustable battery voltage and restart alone.

**Log.** Potential, both references, anode currents and voltages every ten minutes for a year, with real time, kept through a dead battery.

It lives in a sealed box at up to 60 °C ambient, so no fan and no vents. Boards get coated. Supply and anode terminals should take 4 mm² wire and sit away from the reference terminals. The regulator arrangement, the isolation scheme and how you prove a reference is alive are your choice. Fresh-water use, the anodes and the hull fittings are out of scope.
