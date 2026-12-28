# Four-channel cell cycler that recycles its own discharge energy

I have several hundred salvaged prismatic cells to grade, mostly LFP of 15 to 30 Ah with some NMC among them. Each one gets a charge, a full discharge that is logged, and a recharge to storage level. Commercial testers in my price range turn the discharge into heat, and with a rack of them running the room is unbearable by noon. I want a board with four independent channels hung on a common 12 V bus, where a cell being emptied helps fill another one and the wall supply only covers losses. I will probably build three.

Each channel must charge or discharge one cell at anything from 0.2 A to 10 A, constant current then constant voltage. Cell voltage runs from 2.5 V to 4.2 V, and I would like to be able to take a neglected LFP cell from 1.5 V at low current. All four channels are independent in direction, current and chemistry. Cells sit in a fixture on half-metre leads: two heavy current leads, two sense leads and a 10k thermistor per cell. At 10 A the current leads lose a couple of hundred millivolts, so voltage means voltage at the cell terminals.

What I need from the numbers:

- current within 10 mA from 0.2 A to 10 A after calibration, and still there when the board has warmed up
- constant-voltage regulation within 2 mV at the cell
- capacity from a 10 A discharge repeatable to 0.2 % whichever channel a cell lands on
- DC resistance from a current step, good to about 5 % on a 1 milliohm cell, which means resolving half a millivolt out of a 10 mV step

That measurement chain lives beside four converters whose bus-side current is chopped at full amplitude, all at once. If two of them run at slightly different frequencies I expect to see the beat in the logged current, and it won't average out over a constant-voltage taper. Channel 3 must read the same whether its neighbours are idle or flat out in the opposite direction.

The bus is the other half of the job. It is fed by an ordinary 12 V, 20 A enclosed supply. With four channels charging at 10 A it delivers about 185 W. With four channels discharging, the converters push up to about 155 W back, and that supply can't absorb any of it; the bus will simply climb until something breaks. Normally I stagger the cells, but the board has to survive all four discharging together, and the supply being switched off or the last charging cell finishing in that state. I can bolt a resistor bank to a heatsink off the board and wire it to a terminal pair. Whether you burn the surplus there, throttle the discharging channels, or do both is up to you, but the bus must never pass 15 V, and that protection should act without waiting for firmware.

People will do the following, so plan for them:

1. Clip a cell in backwards, with the board on or off, and leave it overnight. Nothing may conduct or be damaged.
2. Clip a cell onto an unpowered board. It must not spark into the bus capacitors or try to run the whole board. It should do nothing.
3. Pull a cell, or one sense lead, while it is carrying 10 A.
4. Leave it unattended when the microcontroller hangs. Each channel needs an over-voltage limit that suits its chemistry (an LFP limit is not an NMC one), an over-temperature cut-off at the cell and an overcurrent limit that work regardless of the code. The safe state is the cell disconnected.

Control is over USB to a PC that has its own earthed supply. The PC sends a test profile and collects voltage, current, temperature, amp-hours and watt-hours once a second per channel. If the PC goes to sleep the test finishes and the results are still there in the morning. The microcontroller, the split between analogue and digital control loops, the switching frequency and the converter are your decisions. Watch where the USB ground connects: ten amps of cell return has no business finding a second path through a laptop shield.

I would like better than 90 % one-way efficiency at 10 A on a cell at 3.2 V or above, since anything less undoes the point of recirculating. That can still be nearly 5 W per channel with the cell almost full, so allow for a 12 V fan with speed control and tell me which parts sit in its airflow. The board lies flat in an open tray in a garage, 5 to 35 °C. Cells along one long edge, bus and dump terminals on the opposite one. Size is not critical. Each channel should have its own status light by its cell terminals.

I don't need channels in parallel, series strings, or a display. Four layers is what I have in mind, with heavier copper if you can show it is needed.
