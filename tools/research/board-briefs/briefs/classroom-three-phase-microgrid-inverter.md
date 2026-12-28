# Three-phase teaching inverter for a 24 V bench microgrid

The inverter boards in our power electronics teaching lab came out of a research project, and I have replaced more transistors in them than I care to count. Students write a control loop, get one sign wrong, and there is a bang. Then somebody clips an earthed scope lead to a switching node and there is another. I want a board that survives second-year students and still lets them do the real work: open-loop modulation, current control, grid-forming, grid-following and droop sharing.

**What it does.** One board turns 48 V DC into three-phase, three-wire AC at 24 V line to line, 50 or 60 Hz, up to 5 A per phase, so about 210 VA. The output should be a sine wave after the on-board filter, under 3 % distortion into a resistive load. Up to six boards then connect to a common AC rail with resistor banks and a small motor on it, and share the load. The rail and its wiring are mine; each board needs only its own output.

**Supply.** Every board gets its own floating 48 V, 6 A bench supply, 44 to 54 V in practice. I keep the supplies separate on purpose, because boards sharing both a DC bus and an AC rail push current round between each other. Bench supplies cannot absorb power. When a student's phase angle is wrong, energy flows from the rail back into the board and its DC bus climbs until something gives. The board has to look after itself there, and nothing a student can touch should pass 60 V DC. Leads get plugged in live and, about once a term, backwards.

**Controller.** STM32G474, because all our exercises are written for it. Students flash and debug it over USB from a lab PC, which is earthed. It needs current in all three phases, the three output voltages, the voltages on the rail side of the contactor, and the DC bus voltage. Currents reach 7 A peak plus ripple; I'd like 1 % of full scale and enough bandwidth for a 1 to 2 kHz current loop. Boards also talk to each other on CAN, over a couple of metres of cable.

**Protection that does not ask the firmware.** This is the part I care about most.

- Any phase current beyond about 12 A turns all switches off within 5 µs.
- No pattern of controller outputs, including reset, a halted debugger or both gates commanded on, can put a short across the bus.
- DC overvoltage and overtemperature also trip it.
- A trip stays latched until somebody presses a button, and a light shows which one it was.
- The contactor to the rail closes only when the voltage across it is small on every phase, whatever the code says. Two boards joined in opposite phase put nearly 70 V peak between lines, and the filter capacitors dump straight into each other long before any current loop reacts. Black start still has to work: the first board on a dead rail must be able to close and then ramp up.

**Scope access.** Students use ordinary passive probes with earthed clips, and I can't buy differential probes for twelve benches. So every test point they are given must accept an earthed clip without harm and without changing what the circuit does. I need the three phase currents, the three output voltages and the DC bus as scaled signals, flat to at least 50 kHz, so that they see real ripple and not a smoothed story. A view of one switching node would be a very good addition if it can be shown honestly. Remember that the power stage floats, and its switching nodes jump 48 V at every edge. The old boards put hash all over the current trace at exactly those moments, and students blamed their code.

**Practical.** DC and AC connections are shrouded 4 mm sockets, DC on one side, AC on the opposite side. USB, CAN and the scope points go along the front edge, away from the power sockets. Six boards stand on a two-tier rack, so keep each within 200 x 160 mm. It has to run at full load for a three-hour session at 30 °C without a fan and with nothing exposed hotter than about 60 °C. Efficiency of 94 % or better at full load would keep that manageable.

Switching frequency, filter, transistor type, where the isolation goes and how current is sensed are your decisions. Tell me what you chose and why, because it will end up in the lab notes. I'd rather have parts I can replace with a hot-air station than the smallest possible board. Grid connection to real mains is not wanted, ever.
