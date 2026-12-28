# New acquisition board for flow cytometers whose electronics have died

Three benchtop flow cytometers in our biology department have good lasers, good fluidics and dead acquisition cards that nobody will repair. I want one board that replaces the lot and that I can stock a spare of.

Six detector preamps, still working, each send a 0 to 10 V unipolar signal down about 1.5 m of coax to a BNC. They are happy driving a few kilohms, not 50 ohms. A cell crossing the laser gives a smooth pulse 1 to 10 µs wide on all six at once (there is only one laser). For every cell we need the height, area and width on each channel, plus a time stamp, sent to a PC over USB. Plan on 10,000 cells per second in bursts. For alignment checks, technicians also want raw pulse shapes from about 100 cells per second.

I'd expect 14 bits and at least 25 MS/s per channel, all channels sampled at the same instant, with the pulse arithmetic done in an FPGA on the board. The trigger is a threshold on any one channel, chosen in software, and one trigger must open the same window on all six. A card that is still busy with the last cell when the next arrives is losing data.

The difficulty is range. Bright beads reach 10 V and dim cells give 2 mV. I want the area of a 2 mV, 2 µs pulse repeatable to 10 %. The signals sit on a baseline that wanders by a few millivolts over seconds with stray light and temperature, so it has to be tracked and removed, but a run of bright pulses must not drag the baseline down and make the following dim cell look dimmer. Debris drives a preamp to its 13 V limit; the channel must survive that and read true again within a few microseconds.

The board also sets the gain of six photomultiplier modules, one 0 to 1 V control voltage each into about 1 Mohm. Tube gain goes roughly as the seventh power of that voltage, so half a millivolt of drift is already half a percent of signal. The outputs must be at zero from power-up until the software sets them, and must never go above 1.1 V whatever fails in the firmware.

Power is what the instrument already has: linear ±15 V, with 300 mA left for this board after the preamps, which share it, and 5 V at 2 A. The PC is earthed at a different wall socket, and on our last improvised repair, plugging in the USB lead put mains hum across every channel. Please deal with that on the board. The FPGA will also be sitting a few centimetres from inputs where 1 mV counts.

It mounts on standoffs in the old card's bay, 200 x 150 mm, with the six inputs and a single gain-control connector along one long edge and USB on the opposite one. Room temperature, fan-cooled, on all day.

Downtime is what I am judged on, so I'd like a status light per supply rail, a test pulse the board can inject into its own inputs, and FPGA configuration that can be updated over USB without bricking it. Converter, FPGA, input stage and isolation scheme are your choice, provided the parts are in normal distribution.
