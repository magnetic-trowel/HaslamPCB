# Handheld counter for bearing sparks on inverter-driven motors

**Input.** One spring-loaded carbon-fibre brush held against the turning shaft, and one clip to the motor frame. Leads are 30 cm at most. Signal to be measured: up to ±60 V between the two, either polarity. The input must survive ±250 V continuously and the static that builds up on belt-driven shafts. It should load the shaft like a decent scope probe: 1 MΩ or more, 20 pF or less.

**Output.** A small display, two or three buttons, and a BNC giving a buffered 10:1 copy of the shaft voltage, quick enough to show the sparks, into a 1 MΩ scope input. We only use battery-powered scopes with isolated inputs, so that output needs no isolation.

**Power.** Two AA cells, 10 hours of use, switching itself off when forgotten. There is no USB or charging, and nothing connects it to earth except the frame clip.

**Size.** The board goes in a handheld case and can be up to 120 x 65 mm, with the brush and clip sockets on one short end and the BNC on the other.

We fit and service drives in water plants and packaging lines. A variable-speed drive puts voltage on the motor shaft by capacitive coupling. On plain mains a volt or two is normal; on a drive 8 to 15 V is common and we have seen more. When the grease film in the bearing gives way, the shaft discharges through the balls, and after enough of that the race is ruined. A grounding ring cures it, but on a large motor that is an expensive guess. A motor-drive analyser answers the question but costs too much to hand out. Our technicians need three figures: highest positive and negative shaft voltage, discharges per second, and total discharges over a timed ten-second run, so they can compare before and after.

The figures we need to trust:

- peak voltage within 5 % for any peak lasting 1 µs or longer
- discharges counted up to 50,000 per second, because bad motors really do that
- counting threshold adjustable from 3 to 20 V of collapse

The difficulty is telling a spark from the drive. Every time the drive switches, the shaft voltage steps as well, sometimes by the same number of volts. Those steps take roughly 100 ns or longer and go from one level to another. A discharge builds first, then drops to nearly zero in a few tens of nanoseconds or less. We want the second counted and the first ignored, for either polarity, and since drives differ the speed limit should be adjustable too. A slow input stage would blur the two together. A motor-frame clip with hundreds of volts of switching noise around it can also create edges that were never on the shaft, and one spark that rings must not count as three.

We would like a button that injects a known fake spark and a known fake drive step, so a technician can see it count one and reject the other before trusting a zero.

It will be used at arm's length from running drives, 0 to 45 °C, with gloves on. No radio. How the edges are judged, in analogue circuitry, fast logic or by sampling, is up to you, and so is the choice of processor and display. The brush itself is ours.
