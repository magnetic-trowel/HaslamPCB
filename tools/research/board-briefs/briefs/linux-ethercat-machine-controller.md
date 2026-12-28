# One controller board for our packaging machines: Linux, EtherCAT and I/O

Every packaging machine we ship, about sixty a year, has a cabinet with a small PLC, a separate drive-bus master and a Linux gateway for recipes and remote support. They come from three suppliers and boot at three speeds, and most of our service calls are about the cables between them. I want one DIN-rail board instead.

The processor is settled: TI AM6442. Our control code runs on its real-time cores and Linux runs on the A53 pair. Check the ordering code before you commit, because some variants have the industrial Ethernet function switched off, and stock is thin.

**Network.** Four RJ45 ports, all gigabit-capable, in two pairs:

- Drive bus: we are the EtherCAT master for up to 12 servo drives at a 1 ms cycle. The second port closes the ring, so one broken cable doesn't stop the machine. EtherCAT itself runs at 100 Mbit/s; we want gigabit there for a later protocol.
- Plant: two switched ports so machines can be daisy-chained.

Cables run up to 50 m beside motor leads.

**Memory.** 1 GB of DDR4 on the processor's 16-bit bus at its full 1600 MT/s, with inline ECC on. We know that costs about a ninth of the capacity and some bandwidth. 16 GB eMMC for the system, and a microSD slot for recovery.

**Retained data.** Counters, recipe position and axis offsets, 32 kB in all, must survive the plug being pulled at any moment for ten years, with a machine that is switched off at the wall every evening. The board should ride through a 10 ms supply gap as if nothing happened. If the gap goes on, it needs a warning and a further 20 ms of full running to save the data and leave the eMMC in a clean state.

**I/O.** Eight 24 V inputs, and eight 24 V high-side outputs at 0.5 A each, short-circuit proof, driving relays and small solenoids. All are isolated from the logic. The outputs have their own 24 V feed, which the emergency stop removes, so they have to report "no supply" without upsetting anything else. All outputs must stay off from power-up until our code enables them.

**Service.** USB-C for the Linux console, one USB-A host port (500 mA), status LEDs, and a watchdog that can restart the board without a visit.

**Power.** Cabinet 24 V, 19.2 to 30 V, shared with contactors and a brake. Expect surges, reversed wiring and slow brown-outs. I expect the board itself to draw under 12 W with the USB port loaded.

**Cabinet.** 55 °C around the housing, no fan, and drives on either side. The four Ethernet transceivers alone make about 2 W, next to a processor and memory that also need cooling. I'd like the heat dealt with on paper, not discovered in August.

The board can be up to 160 x 100 mm. Network, USB and microSD go on one long edge, pluggable field terminals on the other. Six layers if memory and the four network ports really close timing with margin over temperature; eight if they don't. We can live with the cost, but not with a memory error every three weeks.

Regulators, transceivers, the retention method, the isolation parts and how the processor's ports are assigned are yours. Functional safety, a display and wireless are not wanted.
