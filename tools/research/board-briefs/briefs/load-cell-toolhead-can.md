# Printer toolhead board that feels the nozzle touch the bed

Bed probes in enclosed 3D printers drift as they warm up and the first layer comes out wrong, so on the machines I build I want the nozzle itself to do the touching. My hotend mount has a strain gauge bonded into it; I need the board that goes on the back of the extruder motor and runs the whole toolhead.

One cable comes up the drag chain, 2.5 m, constantly flexing: 24 V, ground and the CAN pair at 1 Mbit/s. Use the 4-pin 3.0 mm Micro-Fit style plug my looms already have. Bus termination has to be something I can switch in or out.

What hangs off the board:

- extruder stepper, up to 1 A rms per phase, quiet driver, current set in software
- hotend heater, 24 V, 60 W
- hotend thermistor, 100k type
- two 2-wire 24 V fans, 0.2 A each, both speed controlled
- filament switch
- the strain gauge, full bridge, 350 ohm, on 100 mm of wire

It runs Klipper on an STM32G0B1. Use a gauge converter that Klipper already supports, with a data-ready line, giving at least 500 readings a second.

The gauge gives about 0.2 µV per gram for each volt you feed it, and I need to see a touch of a few grams. Call it a 5 gram peak-to-peak wobble at most with the head standing still, motor energised, heater cycling and fans running, because that is how it really probes. A crash can put 5 kg on it, and the reading must not hit its limit before then. The heater pulls 2.5 A in lumps and the motor driver chops all the time, right next to it.

The chamber runs at 60 °C, the motor behind the board is hotter, and warmth creeps up from the hotend while it is probing. Slow drift can be zeroed before each touch; drift during the two seconds of a touch cannot.

It must fit within the 42 mm square of the motor and use its 31 mm hole pattern, with nothing taller than 12 mm. Plugs need to come out sideways and stay put under vibration. If the processor hangs or resets, the heater must go off.
