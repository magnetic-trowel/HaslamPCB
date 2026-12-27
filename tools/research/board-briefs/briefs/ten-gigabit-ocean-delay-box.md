# Two-port 10 Gb/s delay box that puts an ocean between two racks

Interfaces and limits first.

| Connection | Requirement |
|---|---|
| Two SFP+ cages | 10GBASE-R Ethernet at 10.3125 Gb/s; short- and long-reach optics up to 1.5 W each, or passive copper up to 3 m; plugged while running |
| USB-C | control, statistics and firmware loading from a laptop; does not power the unit |
| 12 V barrel jack | supplied 60 W brick; the unit should draw no more than about 25 W |

It sits in line between two racks in a network lab. Every frame that enters one port leaves the other after a programmed time, 0 to 100 ms beyond the box's own fixed latency, set separately for each direction, with optional random loss and up to 10 ms of added jitter. Our game and storage developers use software emulators today and cannot tell the emulator's timing noise from their own bugs. With jitter set to zero, the delay should repeat within 50 ns whatever the traffic load.

Both directions must run at full line rate at once, at any frame size from 64 to 9,018 bytes, without losing a frame we did not ask it to lose. At 100 ms that is 125 MB in flight each way, plus the jitter allowance. All of it is written and read back continuously, about 5 GB/s before refresh, bus turnaround and bookkeeping, so please leave real margin. The far ends' clocks can differ by 200 ppm, and a day-long run must not slowly fill the buffer.

Our logic is written for a Kintex-7, XC7K160T in the FFG676 package, speed grade -2. That stays. Soldered DDR3 or a memory module is your choice, as are the clocking and the supply arrangement.

Two things worry me. The transceivers need a very clean reference and quiet analogue supplies beside an FPGA core and memory bus that change load abruptly. And heat: the unit goes in a half-width 1U tray, where the air can reach 40 °C, next to optics that must stay below 70 °C. A small fan is acceptable. Cages at the front, power at the rear.

Bypass on power loss, routing and a web interface are out of scope.
