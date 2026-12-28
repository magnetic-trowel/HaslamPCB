# Radar level puck for 1000 litre plastic totes

- Sensing: Acconeer A121 60 GHz pulsed radar, facing down. Our level firmware is written for it. We supply the parts.
- Radio: LoRaWAN, EU 868 MHz, 14 dBm radiated at most, antenna on or attached to the board.
- Power: one primary lithium cell, fitted at our factory and never changed. Five years.
- User interface: none. A magnet held against the lid wakes it for commissioning.
- Envelope: round board, 70 mm diameter at most, inside a sealed moulded puck with 24 mm of internal height. That height includes the cell and the gap and lens under the radar.
- Environment: outdoors, -10 to 50 °C, rain, condensation, some acid vapour.

We manage liquid chemicals for about 300 small sites. The totes are the usual white blow-moulded bottle in a steel cage, roughly 1 m deep inside. Drivers glue a puck to a flat spot on top of the bottle, between the cage bars, and nobody opens the container or drills it. We want to know when to send a truck, so the reading must be within 10 mm, about 11 litres, from 60 mm below the roof to the floor. Closer than that it may simply say "full". It must never report a brimming tote as half empty.

That last point is the difficult one. At 60 GHz a wavelength is 5 mm in air and about 3.3 mm in polyethylene. The bottle wall is nominally 2 mm but varies between 1.5 and 2.5 mm, so from one tote to the next it goes from nearly invisible to nearly the worst possible mirror. Puck base and glue add to the stack, and droplets hang under the roof on cold mornings. All this sits millimetres in front of a chip whose shortest pulse only separates echoes about 30 mm apart. The bare chip also has a beam more than 50 degrees wide and would see the side walls and cage. We will mould a plastic lens into the base; you choose its size and its spacing from the chip, and we cut the tool to your numbers.

Duty is one reading every 15 minutes and one uplink an hour, typically 0.4 s on air. The radar's 1.8 V supply jumps from about 3 mA to 75 mA when a sweep starts and it dislikes ripple. The radio wants up to about 50 mA. A nearly empty cell at -10 °C still has to get through both without the processor resetting. Sleep for the whole puck should be 5 µA or less. Include cell voltage and temperature in the uplink.

The radar library is a precompiled Arm Cortex-M binary taking about 105 kB of flash and 25 kB of RAM, on top of the LoRaWAN stack. Processor and radio may be one chip or two.

The cage is steel within a few centimetres of the 868 MHz antenna, and the board is smaller than a quarter wave. Leave us a way to retune it on a real tote.

Cell type, regulators and how the assembly stacks up are your decision. Housing, glue and the network side are ours.
