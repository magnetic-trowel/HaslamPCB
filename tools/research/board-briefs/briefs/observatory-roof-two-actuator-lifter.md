# Level lifting controller for our school observatory roof

The hinged roof panel on our astronomy club's shed is 2 m wide and opens on two 12 V linear actuators, one at each end. Wired in parallel they drift apart, because one side carries more weight. Last term the twist cracked a frame. I'd like a controller board that keeps them together.

**The actuators.** Each draws up to 7 A lifting its full load and about 20 A if it jams. Full travel is 400 mm at roughly 10 mm/s. Inside each are two Hall sensors, a quarter-cycle apart, giving 5 pulses per millimetre each. They need 5 V and have open-collector outputs. Built-in switches cut the motor at both ends of travel, with diodes so it can drive back out.

**Power.** A 12 V lead-acid battery on a small solar charger, so 11 to 14.8 V. Someone will connect it backwards.

**What it should do**

- Up, Down and Stop buttons on 2 m of cable. Pupils hold Up or Down, and letting go stops the roof.
- Keep the two ends within 3 mm by slowing the leader, without hunting.
- Stop both together if either is overloaded, if its pulses vanish while it is driven, or if the gap passes 6 mm. Reaching an end switch is normal and must not look like a fault.
- After a fault, wait for a fresh press and show which side was to blame. I need a covered way to move one side alone and level the panel by hand.

**The awkward part.** Motor and sensor wires share one 4 m cable per actuator, so the pulses come home beside 7 A of chopped motor current. One false count each second is 8 mm of twist by the end of a lift. The position must be remembered when the power is switched off with the roof at rest. If a battery lead falls off in mid-travel, the board must say it has lost its place and ask to be lowered fully and levelled.

The screws hold the roof up with the power off. The board lives in a ventilated plastic box, -10 to 35 °C and often damp. Screw terminals for the thick wires, please, and a programming header for the club.
