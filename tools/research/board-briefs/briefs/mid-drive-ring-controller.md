# Ring-shaped replacement controller for orphaned mid-drive e-bike motors

**Need.** Mid-drive motors with good windings and gears are being scrapped because the maker has gone and the controller is dead or locked. Independent repair shops want a board that bolts in where the old one sat, starting with one common motor family, and talks to a generic display. Done means: fit it, spin the motor once to calibrate, ride.

**Shape.** Annulus, 90 mm outside diameter, 22 mm hole for the rotor shaft. Four M3 screws on an 82 mm circle. One face lies against the motor casting through a thermal pad; this is the only way out for heat, and the casting itself reaches 75 °C on a long climb. The other face looks at the rotor with 6 mm of clearance, except for a pocket over one 60° sector where parts may stand 16 mm tall. All wiring leaves through a single gland beside that pocket.

**Motor.** Three-phase permanent magnet, 8 pole pairs, up to 4000 rpm. 250 W rated. Phase current 13 A peak of sine continuous, 25 A for two minutes. Field-oriented control, inaudible switching. One 10k NTC in the winding. The freewheel means no regeneration from the road.

**Rotor angle.** The shaft carries a two-pole ring magnet, 30 mm outside diameter, which runs 2 mm above the board around the hole. Sensing goes on the board. After calibration we need the angle within 1° mechanical at any load. What spoiled our first attempt: 25 A in a conductor 20 mm from the sensor makes about 0.25 mT, roughly half a degree against the field we expect there, and it changes with torque so a fixed calibration does not remove it.

**Battery.** 36 V or 48 V lithium packs, 30 V empty to 54.6 V full, on 400 mm of cable, 15 A maximum draw. Packs get plugged in live, with a spark. A failed power stage must not set fire to a bike. With the display off, draw under 100 µA from the pack.

**Other connections**

| Item | Signal |
|---|---|
| Torque and cadence | 5 V supply; analogue, 0.7 V at rest to 4.3 V; 32 pulses per crank turn |
| Wheel speed | reed or Hall switch |
| Brake levers | two normally open switches |
| Display | pack voltage out at 200 mA, switched pack voltage back as the on signal, plus data |
| Lights | 6 V, 3 W total |

Display data is 5 V UART on some bikes and CAN on others. One board should serve both.

**Behaviour.** Our firmware runs on STM32G4, so stay in that family; an integrated driver version is acceptable. Pulling a brake lever must remove torque even if the firmware has hung. A broken or shorted torque sensor wire must read as a fault, not as a strong rider. Assistance stops at 25 km/h.

**Environment.** −10 °C to 40 °C outside. Condensation and gear grease inside. Constant vibration, so tall parts need support. We will conformal coat.

**Open.** Transistors, current sensing method, angle sensor type, how the bulk capacitance is arranged around the ring, supply structure, connectors or solder pads. Four layers preferred. Programming can be on pads reachable before the cover goes on.

**Not included.** Battery management, display, throttle, the thermal pad.
