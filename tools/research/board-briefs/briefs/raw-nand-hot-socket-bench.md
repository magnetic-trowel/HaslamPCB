# Raw NAND bench with a heated socket and supply-current traces

Program energy and charge loss in flash are things my graduate students only read about. I want them to put a bare chip in a socket, wear it out, bake it, and watch both change. Colleagues who recover data from dead drives will borrow the bench.

The board takes one NAND package at a time in a clamshell socket: 152-ball BGA, 14 x 18 mm, 1.0 mm ball pitch, two independent 8-bit channels. An FPGA drives the chip directly so we can issue vendor commands and odd timings. It should manage old asynchronous parts as well as ONFI source-synchronous parts at up to 400 MT/s per pin. Wire both channels, but only one has to run at full speed at a time. Page data and current samples land in memory on the board, at least 256 MB, and go to a PC over gigabit Ethernet. We write our gateware for Xilinx Artix-7, so please stay there. A JTAG header and a trigger output for a scope are also needed.

**The chip's supplies**

| Rail | Range | Load |
|---|---|---|
| Core | 2.3 to 3.6 V, set by software | about 30 mA per die while programming, 50 mA worst case; up to four dies active |
| I/O | 1.2 or 1.8 V, plus 3.3 V for old asynchronous parts | bursts of 300 mA or more while the bus runs |

Students will seat chips badly or put them in backwards. Each rail needs its own fast current trip that saves the chip, and nothing may drive the socket while its rails are off or at the wrong I/O voltage.

**The current measurement** is the reason for building this rather than buying a programmer. Record both rails simultaneously at 1 MS/s, timestamped against the bus commands. On the core rail I want 0 to 300 mA full scale, 200 kHz of real bandwidth and noise below 50 µA rms while the array is programming. The I/O rail can be coarser: 500 mA full scale, 1 mA resolution. A page program is a staircase of pulses, tens of microseconds each, and those steps should be plainly visible. On our last jig the chip ran reliably, but the steps came out as one smooth hump; with fewer capacitors at the socket we saw the steps and got bus errors. The core voltage at the socket must stay within 3 % of its setting regardless of current.

**The heater** holds the package at any setting from 40 to 85 °C, within 1 °C, for days at a time. The socket and heater block are off-board items, about 15 W on a 12 V heater, but the drive, the temperature sensing and an over-temperature cutout that works without the FPGA belong here. Heat that creeps through the board into the current-sense circuitry becomes drift, and the FPGA and memory should not bake along with the sample. Heater switching must not show up in the traces.

Power is a 12 V, 5 A desktop brick. The board sits open on standoffs on a lab bench and fingers go near it to change chips. The socket needs clear space around it for the lid and the heater block; Ethernet and power belong on the far side. Six layers are acceptable.

I leave to you the FPGA size, how the current is sensed and how the rails are adjusted.
