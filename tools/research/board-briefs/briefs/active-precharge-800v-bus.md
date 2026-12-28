# Switched precharge for an 800 V traction bus, no power resistor

The machine is a battery-electric wheel loader, prototype stage, with an 800 V nominal pack (550 V empty, 850 V full) and 1.5 mF of capacitance across the inverter input. Before the main positive contactor may close, that bank has to be lifted from zero to pack voltage. At 800 V it holds 480 J, and a resistor doing the job turns the same 480 J into heat every time. Ours cracked after a service technician cycled the key six times in a minute.

I want the bank charged through a switched inductor at controlled current instead. Constant current makes the arithmetic simple: 1.2 coulombs, so about 4 A average gets there in 300 ms. I need less than 400 ms at 800 V. Instantaneous current may be whatever your ripple choice makes it, up to 10 A.

**How it sits in the machine**

The board bridges the main positive contactor. Its input is pack positive, its output is bus positive, and it has a connection to bus negative. The negative contactor closes first, which is the moment the board sees pack voltage: abruptly, through about 2 m of cable each way. The positive input stays connected to the pack permanently, so with the board idle no more than 1 mA may pass through to the bus.

On the other side is the vehicle controller, on one small locking connector: 5 V at up to 300 mA, a 5 V charge command, and two 5 V logic outputs back to it, "done" and "fault". Nothing else is available. There is no 12 V, and nobody will bring a floating supply to the high-voltage side, so whatever the board needs up there it has to make for itself. The harness and controller are handled by people while the pack is live. Treat the barrier as reinforced, for 850 V DC working voltage.

**Behaviour**

- Command high starts a charge, from whatever voltage the bus happens to be at. Command low, or loss of 5 V, stops the switching within a millisecond.
- "Done" means the bus is within 15 V of the pack as actually measured, not that enough time has passed. The contactor closes on this signal and its contacts pay for any error.
- If the bus has not arrived after 800 ms, stop, raise "fault" and stay stopped until the command is removed. This covers a shorted inverter, and also a heater someone left switched on that holds the bus halfway.
- Six full charges at ten-second intervals, starting from a 65 °C ambient, must do no harm.

No microcontroller and no firmware, please. This function sits in our safety file, and analog and logic parts are far easier to argue there.

**Where I expect trouble**

At the first instant the output is a dead short with full pack voltage across the switch. Current rises in microseconds and then takes something like a millisecond to fall, because almost no voltage is left to reset the inductor. The floating supply is my other worry, and it has to hold up through the whole charge, not only at the start. We measured a commercial isolated driver with a built-in supply that offered only tens of milliwatts for everything beyond itself.

Whatever measures the current has to work next to a node that slews hundreds of volts in tens of nanoseconds. A false trip merely annoys us. A missed trip destroys the switch, and a switch that has failed short leaves nothing but a saturated inductor between an 850 V pack and an empty capacitor. I want that failure to end in an open circuit, contained on the board, not in a fire.

Peak throughput is above 3 kW, but only for a fraction of a second. Size things for energy per shot and the retry pattern rather than for continuous power. I don't want a heatsink with a fan.

**Mechanics**

It goes in the sealed contactor box: -30 to 65 °C, vibration, and occasional condensation after a cold night, below 2000 m altitude. Available space is 160 x 100 mm with 45 mm of height above the board. High-voltage wires go to screw terminals or bolted lugs at one short end, the controller connector to the other. We will coat the finished board, but I would rather the spacings were right without relying on it.

Inductance, ripple, switch technology, how the current is sensed and how the end of charge gets back across the barrier are all your decisions. Bus discharge, contactor drive and insulation monitoring live elsewhere.
