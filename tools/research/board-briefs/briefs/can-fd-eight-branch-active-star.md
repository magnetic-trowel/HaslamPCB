# Eight-branch isolated active star for CAN FD

Every bay in the hall where we commission mobile robots has its own cable back to one cabinet, so our CAN network is a star, whatever the textbook says. What sits in the cabinet now is a box with all the CANH wires on one bar and all the CANL wires on another. At 500 kbit/s classic CAN we got away with it. Since the robots moved to CAN FD with 5 Mbit/s data, the reflections from the seven other cables land in the middle of the bits, and one robot with a wet connector takes down the whole hall.

I want a hub that makes every bay its own clean, properly ended piece of bus.

**What it does**

Eight branches. Each has its own transceiver, its own termination at the hub end, and its own isolated ground and supply. When any device on any branch sends a dominant bit, the hub sends it out on the other seven. When several devices talk at once during arbitration, everyone has to see the same result as on one wire, acknowledge bits included. It doesn't store or filter frames.

I tried this once on a bench with two transceivers wired back to back. The first dominant bit went across, came back through the other side's receiver, and the pair held each other dominant until the power was pulled. Anything the hub drives onto a branch shows up on that branch's own receiver a couple of hundred nanoseconds later, and it has to tell that echo from a device really talking there. The awkward cases are two branches dominant together with one letting go first, and the 200 ns bits, where the echo of one bit is still arriving when the next begins.

**Timing**

- Arbitration runs at 500 kbit/s with the sample point at 80 %. Branches are up to 15 m, so 30 m of cable between two robots plus the hub, both ways, must fit. Keep the delay from any port to any other under 280 ns, worst case, isolation included.
- At 2 Mbit/s data it has to work with margin on worst-case datasheet figures, sampling at 70 %.
- 5 Mbit/s is what we actually use, on branches of 5 m or less. The hub will stretch or shrink bits a little, on top of what the robots' own transceivers do, and out of 200 ns there isn't much to give away. Show me the sum. If it needs a different sample point from our 70 %, say so and I'll change the robots.

There will always be unterminated stubs inside the robots, so expect some ringing on every branch. It has to be dealt with well inside a 200 ns bit.

**When a branch goes bad**

A branch stuck dominant must be dropped within 1 ms, while the other seven carry on. Let it back in by itself once it has been quiet for about 100 ms. A branch with CANH or CANL shorted to 24 V, to ground or to each other must not damage the hub or drag down any other branch's supply.

Each branch gets a green activity light and a red one for "dropped", visible from the front of the cabinet.

A small microcontroller should count dropouts per branch and report them over a USB-C socket for a laptop, and let me mute a branch by command. Repeating and dropping branches must keep working if it crashes, or while somebody is reflashing it. After power-up the star should be passing traffic within half a second, and it must not throw rubbish onto the branches while it starts.

**Power and wiring**

The cabinet supplies 24 V, really 18 to 32 V, with contactors on the same rail that kick it to 60 V for a moment, and someone will wire it backwards. A transceiver takes up to about 70 mA at 5 V while dominant, and in normal traffic seven or eight are dominant together, so the isolated side adds up to nearly 3 W in pulses that follow the data.

The robots' grounds can differ by tens of volts when chargers are running. The barrier should stand 1.5 kV for a minute, between any branch and the hub and between any two branches. The cables pass motor drives and get plugged in live, so expect surge and ESD on every bus pin.

Eight small isolated supplies switching side by side are a good radio transmitter, with the bus cables as aerials. We have wireless e-stops in that hall.

**Mechanical**

DIN-rail box in a closed cabinet, up to 55 °C inside, no fan. The board should be no larger than 160 x 100 mm, with the eight branch connectors along one long edge, lights next to them, and 24 V and USB on the opposite edge. Branch connectors are pluggable screw terminals with four ways: CANH, CANL, ground, shield.

What the repeating logic is built from is your call, and so is the isolation scheme. I don't need wake-up over the bus, CAN XL, or two hubs chained together.
