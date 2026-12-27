# Blade-contact detector and brake driver for a classroom rig

An insulated 10 inch saw blade spins on a bench motor inside a locked polycarbonate box, and a slide feeds a hot dog into it. This is the home-made rig we teach saw safety with at our trade school. When the hot dog touches, a brake grabs the arbor. It shows students how contact detection works and how it gets fooled. It is not a guard, nobody's hand goes near it, and I want that printed on the board.

The present electronics are a hobby microcontroller and a rat's nest. It trips when the motor brushes spark, misses about one hot dog in five, and reads differently with my laptop plugged in.

**Sensing.** Two copper plates sit near the blade without touching it, each with roughly 10 pF to the blade. One puts a 200 kHz signal of about 12 V onto it; the other picks up what is left. The blade has something like 200 pF to the frame, wobbling as it turns. Touching it with a person-sized load, about 100 pF, pulls the signal down by about 30 %. A lone hot dog is too small to count as a person, so the slide has a wire back to the board, and the board should provide that stand-in body, switchable in and out.

At 4000 RPM one tooth is on the hot dog for only about 100 microseconds. I want the brake fired within 50 microseconds of a solid touch, and no trips in ten minutes of dry pine with the motor running. Damp wood drags the signal down slowly over seconds. The detector should follow that drift, with a switch to defeat that so the class can watch wet timber trip it. Threshold on a knob.

The plates are 40 cm from the board on whatever cable you specify. Its own capacitance will dwarf 10 pF. The blade is belt driven and insulated, so it also charges up and spits sparks at the plates.

**Brake.** It is a 12 V electromagnetic clutch-brake off a ride-on mower: 2.7 ohms, about 30 mH, on a metre of wire. I want 4 A flowing within 5 ms of the decision, then ordinary 12 V holding for two seconds, then release. Store the energy for that kick on the board, under 60 V, draining itself to a harmless level within ten seconds of the plug being pulled. It should be ready again in half a minute.

**The rest.**

- 12 V, 6 A supply. The motor has its own mains controller, with a 24 V, 100 mA stop loop that my board opens on a trip.
- Lid switch: lid open means motor stopped and brake store disarmed, in hardware.
- Arm and reset buttons, and lamps for armed, tripped and "sensor cable fault".
- USB to a laptop. After each trip I want the received signal level, the threshold and the brake current, from 20 ms before to 80 ms after, in steps of 5 microseconds or finer.

The recording has to survive the brake firing: several amps dumped from the same board that is listening for microamps. Whether the decision is made in analogue hardware or in the processor is up to you, as long as the timing holds while USB is busy. The board can be up to 160 x 100 mm, with sensor connections at one end and brake and power at the other.
