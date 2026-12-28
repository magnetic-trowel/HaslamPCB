# USB-C powered silent motor drive for a camera slider

The drive in my motorised slider has died and the company that made it is gone. I want one board that bolts to the back of the motor and runs from a USB-C laptop charger instead of the old proprietary brick. I'd use the same board on a turntable and a pan head, linked by CAN.

The motor is a big gimbal type, three-phase, 11 pole pairs, about 0.8 Ω per phase, roughly 0.15 N·m per amp. It drives the belt through a pulley of 10 mm radius. The camera and carriage weigh up to 10 kg.

Two kinds of move matter:

- **Crawling.** For time-lapse and macro it goes as slow as 0.1 mm/s, about one motor turn every ten minutes, and the footage shows every tremor. I want the carriage within 0.03 mm of a perfectly smooth motion, and no whine or hiss that a microphone half a metre away picks up. The old driver chip's built-in phase current sensing was good to only a few percent between phases. I'd like 1 %, with an offset under 10 mA after zeroing at rest.
- **Whipping back.** Up to 1 m/s, with 5 A peak in the phases, stopping in 0.2 s. This can repeat every two seconds all afternoon.

Stopping is what I think killed the old one. A 10 kg load at 1 m/s carries 5 J, and a USB-C charger will not take any of it back. The board has to get rid of it, without the supply rail climbing past what the parts can stand, and nothing may ever push current out of the USB connector. This must still work if somebody pulls the cable in the middle of a fast move, or if the firmware has hung. A drive that protects itself by simply letting go of the motor sends my camera into the end stop.

**Power.** Ask the charger for 28 V at up to 5 A. With a charger or cable that only manages 20 V, run slower. From a plain 5 V port, wake the electronics for setup over USB and leave the motor off. The port expects very little capacitance at plug-in.

**Position.** An absolute magnetic encoder, 14 bits or better, reads a magnet on the end of the motor shaft. The board mounts on four M3 holes in a 55 mm square centred on the shaft, leaving 3 mm to the magnet face. The encoder will be a few millimetres from the motor's own magnets and near the phase currents, and an angle error there looks just like judder. I can calibrate whatever repeats every turn, but not what changes with load.

**Connections.**

- USB-C on one edge, reachable with the board mounted
- three motor wires, 100 mm long
- CAN in and out, 1 Mbit/s, up to three boards over 6 m, each on its own charger
- two end-stop switches on 2 m of wire
- a debug header

I run SimpleFOC, mostly on STM32, so pick a processor it supports well.

The board should fit a 65 x 65 mm square, with 15 mm of height on the side away from the motor. There's no fan, the room is up to 35 °C, and the housing is plastic. Keep the hot parts away from the encoder and my fingers. One bridge chip or separate transistors, your choice.
