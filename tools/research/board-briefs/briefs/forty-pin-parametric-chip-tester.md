# 40-pin vintage IC tester with per-pin measurement

**Purpose.** Bench instrument for a repair shop sorting used logic, memory and CPU chips, 1970s to early 1990s. The current tester is functional only and 5 V only, needs hand jumpers for the power pins, and rejects good 7438s because it does not understand open collector. The replacement must need no jumpers, and must say why a chip failed: which pin, and what was measured there.

**Socket.** One 40-pin ZIF, accepts 0.3 in and 0.6 in DIP, 14 to 40 pins. Smaller parts sit at the pin 1 end, so the far-side supply pins move with package size. It is cycled several hundred times a day and wears out, so make it replaceable.

**What a pin has to do.** Any pin may be an input, an output, an open-collector output or a tri-state bus. The tester has to drive it, load it, let go of it and read it against TTL or CMOS levels. Power and ground are the awkward part. Corner pins are the usual places, but older TTL such as the 7490 and 7476 has them mid-row. We do not insist that all forty positions can be supply or ground. Work out from the packages which ones are worth it, and give us the list with any common part you had to leave out.

**Supplies for the chip**

- Main supply, settable from 4.5 to 5.5 V. The hungriest parts we see are NMOS CPUs of the 8086 class, around 350 mA.
- +12 V and -5 V for the 4116 DRAM and 2708 EPROM: allow 100 mA and 60 mA. No other parts we see need these rails, so they can go to only the positions those two use. Every pin must still survive them.

On those two chips -5 V must arrive first and leave last, including on a fault trip or when somebody pulls the USB cable. The wrong order can destroy the part under test.

**Measurements we would act on**

| What | Why |
|---|---|
| Input and off-state leakage, either direction | NMOS memory limit is 10 uA; we want to trust a reading of 8 against one of 12 |
| Output voltage under rated load | up to 48 mA sink on a 7438, where the limit is 0.4 V |
| Supply current | within 5 %, to spot tired or relabelled parts |

These can be slow and done one pin at a time. A 40-pin part should finish in a few seconds.

**Speed.** Memories get graded: a 150 ns DRAM must be told from a 200 ns one, at low, normal and high supply. Those parts were specified driving two TTL loads and 100 pF, so your pin circuit does not have to be much lighter than that. CPUs need a steady clock of a few megahertz and logic only has to work. No timing measurement on logic.

**The conflict.** On the pins that can be power, everything meets on one node. A switch good for the CPU's supply current is large, and its capacitance and leakage land on a pin that at other times carries a fast address edge or a microamp measurement. The chip must see its supply within 5 % of the setting, at its own pins, and a weak ground path spoils a reading just as surely as a weak supply. DRAMs also take sharp gulps of current every cycle. If the supply dips at the socket we will see false failures.

**Abuse.** Expected daily: chip in backwards, chip offset by one row, chip shorted supply to ground, +12 V arriving on a signal pin through a dead chip, static from hands. None may damage the tester, and a backwards chip should normally survive too. So look for empty, reversed and shorted parts gently before applying full power, and do not rely on software to cut the power on a short. The socket is dead whenever no test is running, with a lamp to show it.

**Control and power.** USB-C from an ordinary 5 V, 3 A supply. The same connector carries results to a PC, and full speed is enough. It must also run alone: small display on a header, a few buttons, one of them start, and local storage for a few thousand device definitions. FPGA, microcontroller or both is your decision, as is how much of the pin circuit is shared. The microamp measurement shares the board with several converters and forty fast drivers.

**Mechanical.** Open bench unit in a low case. ZIF at the front with clear space for a hand and its lever, USB at the rear, nothing taller than the ZIF body in front of it. No fixed size, but one board, assembled mostly by machine. We repair our own tools, so a faulty channel should be easy to find by comparing it with its neighbour, and the rails should be reachable with a meter.

**Not needed.** The 8080A and other CPUs with 12 V clocks, programming EPROMs, in-circuit testing, 48-pin packages, PC software.
