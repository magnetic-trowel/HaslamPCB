# Four floating potentiostats that can share one beaker

Ageing studies on our electrochemical sensors tie up the one good potentiostat for weeks. This board replaces the queue: four independent three-electrode channels, run in parallel, unattended, logging to a lab PC.

Each channel holds the reference-to-working potential anywhere within ±1.5 V, set in steps of 50 µV or finer, and measures working-electrode current from 10 mA full scale down to where 10 pA is clearly visible. The counter electrode needs at least ±8 V of drive at full current, because some of our electrolytes are resistive. Ranging is automatic, and a range change must not let go of the cell: a potential glitch can spoil three weeks of ageing. We run fixed-potential holds, steps, and cyclic sweeps up to 1 V/s. On the ranges above 1 µA I want 1,000 readings per second; at the bottom, 10 per second with under 1 pA rms of noise into a resistor dummy cell is enough.

Often all four sensors sit in the same beaker, on an earthed stirrer hotplate. Any two channels with a common connection will then drive current through each other's electrodes, so every channel must float from the other three, from the PC and from earth. This is functional isolation; there is no mains or hazardous voltage. My acceptance test uses four resistor dummy cells joined at one common point. Stepping one channel through its full 10 mA must leave the others, on their lowest range, within 20 pA of where they were, one second later.

The difficulty is that the isolation itself injects current. Four floating supplies means four switching converters, and 10 V of 500 kHz ripple across just 10 pF is hundreds of microamps, looking for a way home through a cell that is being measured to picoamps. It doesn't average to zero if an amplifier rectifies it. The working-electrode node is equally unforgiving about the board: residue, humidity, protection parts and range switches all leak more than the signal if treated casually. Reference inputs must draw less than 10 pA too, or they slowly polarise the electrode.

Connections and housekeeping:

| | |
|---|---|
| Cells | counter, reference, working and shield per channel, on 1 m screened leads, all on the front edge |
| Host | USB to the PC on the rear edge, streaming all four channels with timestamps |
| Power | 12 V desktop supply, 2 A, rear edge |
| Per channel | one status light: idle, running, overloaded |

A cell must be left truly open-circuit at power-up, on loss of power, and whenever its channel is idle. If the PC reboots, a running experiment carries on and at least an hour of 10-per-second data is held for it.

The room is 18 to 28 °C and the board lives in a metal case, so some height is fine for local screening. It can be as wide as a 19-inch 1U shelf case allows, about 400 mm, though smaller would be welcome. After calibration I need the potential within 1 mV and the current within 0.5 % of range, and both should stay there through a run of several weeks. I'd rather have four identical channels that calibrate well than one clever shared one. Converter topology, processor arrangement, ADC, range count and switch technology are your decisions. Impedance spectroscopy is out of scope.
