# Power hub for a twelve-motor walking robot

Hi,

This board sits between the battery and everything else in our quadruped. Bought boards do most of the job, but none handled the fault that keeps putting our robot on the floor.

## The problem we want solved

When the robot lands from a jump, all twelve drives brake and push current back towards the battery. If the pack is nearly full, or cold, its protection circuit sometimes opens at that moment. The bus shoots up, every drive faults, and the robot loses all power.

Our drives fault at 58 V and are damaged above 63 V. A full 12S pack is already 50.4 V. Assume up to 1.2 kW still arriving for up to 100 ms after the pack disappears. That is how long we need to warn every drive and stop the braking. The bus has to stay below 58 V throughout. The drives' own capacitors only buy you a millisecond or so.

A braking resistor bolted to the chassis is fine. Give me a connector and tell me what to buy. If the drives never stop, the hub mustn't cook itself or the resistor. And the hub's own electronics must stay alive through the event, since they send the warning.

## Input and outputs

- Battery: 6S to 12S lithium-ion, 18 to 50.4 V, on an XT90. 45 A continuous and 90 A for a second going out, and up to that same 1.2 kW coming back.
- Six XT30 outputs: four legs, the computer and one spare. A leg takes 15 A continuous (not all four at once) and 35 A for a second. A shorted leg cable should cost us that leg, not the robot. Fuses or electronic protection, your call, but remember that current goes both ways.
- Off, the battery must be fully disconnected, whichever side is at the higher voltage.

## Switching on

The load is up to 4000 uF, mostly inside the drives. I'd like it brought up without a spark or a pack trip in under a second. If there is a short on the bus, or something is already drawing power, the hub should give up safely and report it. People will press the button again at once, so repeated tries into a short must be survivable.

## Control and telemetry

A panel switch with an LED sits on a short cable. CAN-FD at 5 Mb/s goes to the robot computer. Over CAN I want pack and bus voltage, current with sign, energy used, temperature and the state of each output. 2 % on current is enough. The computer needs to be able to delay a switch-off until it has sat the robot down. When off, the board may draw at most 300 uA, as packs stay connected for weeks.

We write the firmware and are comfortable on STM32G4.

The bus limiting must work even if that firmware has crashed.

## Fitting it in

The space is 110 x 75 mm with 25 mm of height, connectors included, inside a closed body with no fan. Air in there reaches 45 °C. The battery cable arrives at one short end, with two legs along each long side. One face can touch an aluminium plate if you tell me where. Landings are hard, so heavy parts need to stay put.

Thicker copper and hand-soldered connectors are fine. I don't need battery charging, cell balancing or a 5 V supply for the computer.
