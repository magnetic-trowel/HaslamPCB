# EtherCAT joint controller for a seven-axis arm

One of these goes in each joint of a small arm, seven in a chain. It closes the motor loops, reads two encoders, and stacks on our existing 48 V, 15 A three-phase power stage. The 48 V does not come onto this board, but the stage switches at 20 kHz about 10 mm below it.

**Envelope.** Round, 56 mm diameter, 14 mm clear centre hole for the cable bundle. 8 mm of height above, 4 mm below. Cables enter from one side and leave from the other. RJ45s do not fit; use small locking connectors.

**Network.** EtherCAT in and out, 100BASE-TX, up to 1 m between joints. Cycle time 250 µs, with all seven joints acting on the distributed clock to within 1 µs. Our slave stack is ported to the LAN9252, so keep that controller.

**Encoders.** Motor side and output side, both absolute BiSS-C over RS-422, 10 MHz clock, 5 V at up to 150 mA each, 0.3 m cables. Both are read on every 50 µs control period, sampled at the same instant. A shorted encoder cable must not take the network down.

**Power stage connector.** Six PWM signals and one enable at 3.3 V, three current-sense voltages (0 to 3.3 V, centred on 1.65 V), a 0 to 3.3 V temperature signal and an active-low fault line. Choose the connector and its position; we will match them on the stage. The board also supplies the stage's gate drive: 12 V, 80 mA, into 47 µF. We want the current signals good to 11 effective bits, averaged over a control period, with the stage running.

**Supply.** A 24 V logic feed, separate from the motor bus, so position and communications survive an emergency stop. It is daisy-chained through all seven boards: expect 18 to 30 V at the last one, and allow 3 A to pass through. Consumption per joint 5 W or less, encoders and gate supply included.

**Safe torque off.** Two 24 V inputs, also passed down the chain. Either going low must stop the motor from being driven within 10 ms, with no processor or firmware involved, and no single failed component may leave the motor drivable. The stage stops without its enable or without its gate supply. The safety relay tests its outputs with low pulses up to 1 ms long, and those must not trip anything. The processor must see both channels to report a dead one. We will handle certification.

**Processor.** STM32G4 family; that is where our motor code lives. SWD access with the joint assembled, plus EtherCAT status LEDs.

**Where we expect trouble**

- Two Ethernet ports, two fast encoder links and analogue current signals sit directly over a chopping inverter. Our prototype had encoder CRC errors that came and went with motor current. The motor cable and its shield return through the same housing, which is bonded to 0 V at the arm base only.
- Heat. The joint is sealed and the air inside reaches 50 °C. Around 2 W has to get out through the aluminium mounting ring, which clamps the outer 2 mm of the board.
- One board's encoder, processor or gate supply fault should leave the frames passing.

**Left to you.** Magnetics or another way of coupling the ports, whether any interface is isolated and where, connector families, layer count, and how parts are split between the two faces. No brake output.
