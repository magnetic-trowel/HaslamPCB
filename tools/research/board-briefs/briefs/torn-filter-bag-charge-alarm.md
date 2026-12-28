# Torn-bag alarm for a dust collector returning air to the shop

Our cabinet shop filters the air from its saws and sanders and blows it back into the building. When a filter bag tears, fine wood dust comes back with it. This board watches the clean-air duct and raises an alarm within a minute.

A stainless rod, about 300 mm long, sticks into the duct through a PTFE insulator. Dust grains striking or passing it leave a tiny charge; more dust means more current. The board sits in a metal box bolted directly to the duct.

**Measurement**

- Current of either polarity, usable from 10 pA to 100 nA
- Averaged over about 5 s; accuracy of 20 % is plenty, but a stable zero matters
- Self-test on demand that proves the input still sees picoamps and that the insulator is not leaking

**Alarm**

- A button starts learning the normal level (kept through power cuts), including the brief puff each time compressed air cleans the bags
- Alarm when the level stays well above normal for 30 s
- One changeover relay, 24 V DC at 2 A, which also drops out on power loss or board fault
- Lamps for healthy, learning and alarm, and a bar showing present level

**Supply and surroundings**

- 24 V DC from the machine panel, 18 to 30 V, shared with contactors and solenoid valves, over 20 m of cable
- 0 to 50 °C, dusty, sometimes damp on winter mornings
- Large motors and variable-speed drives within a few metres

**What makes it difficult**

The rod is also an antenna. Mains pickup can be many times larger than the dust current, and it must average to nothing rather than turn into a false reading. A burst of dry dust can charge things to kilovolts and discharge into the input, yet ordinary protection parts leak more than we are measuring. Dust and moisture on the insulator or the board are just as bad: with 10 mV across it, a 1 GΩ film already passes 10 pA.

The rod must never be left floating to build up charge, powered or not.

Amplifier, processor, ranging and board shape are open. Dust concentration in mg/m³ and explosive-atmosphere certification are not required.
