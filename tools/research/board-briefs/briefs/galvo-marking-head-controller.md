# Motion and laser controller for a salvaged CO2 marking head

Our materials lab bought a scrapped bottle-coding machine. Its two-axis digital scan head, lens and 15 W RF-excited CO2 laser all work; its controller is dead. We want to score test patterns into polymer film, both stationary and moving on a small conveyor.

The board receives a pattern over 100 Mbit Ethernet, buffers enough that a network pause never stalls a mark, and plays it out. USB is only for loading firmware.

**Scan head.** XY2-100 over a 5 m cable: differential clock, sync, X and Y out, status back. The clock is 2 MHz with 20-bit frames, giving 100 000 positions per second on each axis. This head's D-sub 25 wiring, inverted line first, is clock 1/14, sync 2/15, X 3/16, Y 4/17, status 6/19, reference 13. The head has its own power supply, and mirror current pulls its reference around.

**Laser.** One 5 V pulse-width input on a BNC, 2 m away. It needs a continuous 5 kHz train of 1 µs pulses, within 20 %, to keep the gas ready. It begins lasing near 3 µs and may go to 95 % duty. Its 30 V, 6 A supply is electrically filthy and must share no ground with our logic.

**Conveyor.** A 5 V, 100 mA differential quadrature encoder, powered by the board, on 3 m of cable, 10 µm per count, film speeds to 1 m/s.

Timing is the scientific requirement. On our first attempt, with a hobby processor board, line starts wandered by over half a millimetre at 3 m/s because the laser's pulse train ran free of the position stream. A fixed delay is harmless, since we calibrate it out. Variation is not: laser-on edges must hold to within 1 µs of the position frames, with the offset adjustable in 1 µs steps.

The enclosure lid has two switch contacts. Opening either one, or breaking a wire, must stop all laser pulses and release a contactor (24 V, 200 mA coil) in the laser supply. No firmware may be involved, and closing the lid must not restart anything by itself.

Supply is 24 V DC from the cabinet. The board mounts inside it, next to the laser supply. Microcontroller, FPGA or both: your choice.
