# Drive and gap-sensing board for a five-axis magnetic bearing rig

The levitated spindle in our university machine lab won't run quietly. A 3 kg rotor floats on electromagnets, five axes, two opposed coils each, and turns at up to 12,000 rpm. The present electronics are three boxes and a loom. With the loop open and the shaft dead still on its stops, the position reading moves 8 um whenever the coil duty changes. Close the loop and the rotor sings. I want one quiet board instead.

**Coils.** Ten, each about 1.1 ohm and 4 mH with the rotor centred, on 1 m leads. Each carries 1.5 A of bias, and the controller pushes one of a pair up while pulling the other down, anywhere from 0 to 3 A. Current never reverses, but it must be driven down as hard as it is driven up, because the bearing needs useful force out to at least 1 kHz. That is about 12 A per millisecond at 48 V. Every coil's current must be measured to about 1 %.

**Gap sensors.** Ten small eddy-current probes, plain coils of about 25 uH, two per axis facing each other across the shaft, on 0.6 m of thin coax. The board excites them and turns each pair into one differential position signal. Full travel is ±0.25 mm before the shaft touches the backup bearings, and changes each probe's inductance by only 10 % or so. I need 1 um rms or better over 5 kHz, with every power stage switching. The inductance-to-digital chip I tried was too slow. The probes sit a few centimetres from the magnet coils, so some rubbish arrives down the cable.

**Control.** One real-time microcontroller on the board, Cortex-M4F or M7. Every 20 kHz cycle it takes five positions and ten currents, all sampled at a known moment relative to the switching, and updates ten outputs. Delay costs us as surely as noise does. Bring out CAN to the separate spindle drive, USB for tuning, a once-per-turn pulse input (5 V), and a "bearing healthy" contact (24 V, a few milliamps) that the drive uses as its run permission.

**Supply.** 48 V DC, 5 A, shared with the spindle drive. The coils burn about 25 W on bias alone, 50 W at worst. When the mains fails the drive brakes the rotor and feeds the bus, but it takes up to 20 ms to start, and after that the bus wanders between 36 and 58 V. The board has to keep the shaft up through that gap on what it has stored. If the bus doesn't come back, there must be enough left to lower the shaft onto the backup bearings over another 40 ms or so. The old one just let go, which has cost me two sets of backup bearings.

If the processor hangs, the coils must go to zero and the healthy contact must open without its help. A shorted coil lead shouldn't kill anything.

The board bolts to an aluminium plate in a ventilated cabinet, 10 to 40 °C, with coil and supply terminals on one long side and the probe coax on the other. Up to 250 x 180 mm. I can bond hot parts to the plate, but not if they're scattered among tall ones. Locking connectors throughout, and none that lets a probe plug into a coil port.

Power stage, probe frequency, converters and switching rate are up to you.
