# Four-channel universal input slice, every channel isolated, 12 mm DIN module

**Purpose.** We are automating a pilot plant for a process lab. Sensors get swapped weekly, and the technicians should not have to swap cards with them. Each of the four inputs must take whatever is wired to it, with the type chosen in software and no jumpers. Several slices sit side by side on a DIN rail next to our own bus coupler.

**Field side.** Four pluggable 4-pole spring terminal blocks, 3.5 mm pitch, one per channel, in a row up the front edge. On the same four terminals of any channel:

| Type | Range | Error allowed at 0 to 55 °C ambient |
|---|---|---|
| Thermocouple J, K, T, N | full type range, below 0 °C included | 1.5 K for type K from 0 to 600 °C, cold junction included, sensor excluded |
| Pt100 / Pt1000, 2-, 3-, 4-wire | -200 to 600 °C | 0.5 K, 3- or 4-wire |
| Voltage | ±10 V, readable to ±11 V | 0.1 % of range, input at least 1 Mohm |
| Current | 0/4-20 mA, readable to 24 mA | 0.1 % of range, no more than 2 V drop |

Field cables run up to 50 m, shielded, along cable trays with motor wiring in them; the shields are clamped to the cabinet rail, not to the slice. The current transmitters have their own 24 V supplies, so the slice need not power loops. The technician wants to know when a thermocouple or RTD wire has come off.

**System side.** One backplane connector along the rear edge, carrying 5 V (4.75 to 5.25 V) and one 3.3 V SPI port with a single chip select, clocked at up to 5 MHz. The coupler sees one device, not four, so something on the slice has to merge the channels and hold the configuration and calibration. Choose a connector that suits a slice pushed onto a rail.

**Rate and noise.** Ten readings per second on every channel, all four running at once, with 50 and 60 Hz rejected. On the thermocouple range, noise no worse than 2 µV peak to peak at that rate.

**Isolation.** Every channel from every other channel, and all of them from the backplane: 100 V continuous, tested at 1 kV AC for one minute. This is functional isolation for plant earth differences. Nobody will connect mains to it.

**Size.** The module is 12 mm wide outside. After the plastic, the board may be at most 100 x 75 mm, with 5.5 mm available above it and 2 mm below. Only the field terminal blocks and backplane connector may be taller, because the housing is open there. That rules out most ready-made isolated converter bricks.

**Power.** 1.5 W for the whole slice, all channels active. No airflow.

**Where the trouble is**

1. *Grounded thermocouples.* Most of ours are welded to the tank, and the tank is earthed somewhere else. The slice we tried last read perfectly on the bench and wandered by several degrees on the plant. Four little isolated supplies switch within centimetres of inputs where 40 µV is one degree, and whatever leaks across each barrier has only the sensor cable to return through. I want less than 0.3 K of change when a type K lead is moved from floating to earthed, and the same limit with 50 V at 50 Hz between that lead and the backplane.

2. *Heat at the terminals.* The cold junction is the terminal block, not some spot on the board, and there are four of them spread over about 60 mm. Three neighbours in current mode, each measuring 20 mA, plus the slice's own supplies, will warm one end more than the other. The thermocouple figure in the table must hold in that condition and with modules on both sides.

3. *Everything shares four terminals.* The part that measures current must be disconnected in the other modes, and whatever disconnects it leaks a little when hot. So does surge protection. Microvolt readings will see it first.

4. *Wiring mistakes.* Someone will put a 24 V supply straight across an input set for current. Any pair of terminals of a channel must survive 30 V, either polarity, indefinitely and in every mode, including unpowered. It may stop measuring until the fault is gone; the other three channels must carry on. Terminals should also take a 1 kV surge through 42 ohm.

**Your choice.** One converter per channel or a shared one, how the isolated supplies are made, how the inputs are switched, how many cold-junction sensors and where they sit. Four layers preferred; six is acceptable if you can show what it buys.

**Not needed.** HART, sensor supply, hazardous-area approval, channel display. One status LED per channel, visible at the front between the terminal blocks, is enough.
