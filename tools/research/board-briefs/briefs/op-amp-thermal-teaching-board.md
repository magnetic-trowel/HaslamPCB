# Transistor-level op-amp that students can upset with a fingertip

For a second-year analogue course. Students know the three-stage op-amp as a drawing; I want them to touch it, probe it, spoil it and put it right. The existing big 741 kits show the circuit well but have nothing to say about matching or heat, and those are the two lessons I care about. Twelve boards, used by pairs of students with a bench supply, a scope and an ordinary multimeter. No processor.

**The amplifier**

- Discrete bipolar: input pair, gain stage, class-AB output, with whatever bias and current sources it needs. Runs from ±15 V.
- Open-loop gain above 50,000 into 2 kΩ, with ±10 V swing.
- Output good for ±20 mA, limited somewhere around 30 mA, and able to sit shorted to ground all afternoon.
- Stable as a follower driving 100 pF, and still stable with a 10x scope probe on any internal node.
- The compensation capacitor plugs into posts, so students can shrink it and watch the ringing start.

**The experiments**

- Links choose between two input pairs: a matched dual (DMMT3904W or similar, specified to 2 mV) and two loose 2N3904s in sockets that students swap.
- With the matched pair, offset under 3 mV before trimming. An offset trimmer can be linked in or out.
- Two small heaters of about half a watt, each with its own switch and lamp. One warms the output stage; the other warms just one of the loose transistors.
- Warming one loose transistor should move the offset by at least 2 mV within a minute. A finger should do something visible too.
- Links also set it up as a follower, or with enough gain to read 100 µV on the multimeter.
- With the matched pair selected, neither the output-stage heater nor a heavily loaded output should make the offset creep by more than 100 µV.

**The board**

- Laid out to read like the textbook schematic, left to right, with the circuit drawn in the silkscreen and a labelled post on every internal node that takes a clip lead. About A5, so two people can see it.
- Input, output, ground and supply on 4 mm sockets. The supply leads will be swapped sooner or later, and one rail will come up without the other.
- The loose transistors, plug-in parts and posts are through-hole; the rest may be surface mount and factory assembled.
- Bare board on rubber feet, in a room with an air conditioner.

**What makes it hard**

A base-emitter junction moves about 2 mV per kelvin, so 0.05 K between the two halves of the input pair already uses up my 100 µV. One end of the board must hold its two halves at the same temperature while the other end is deliberately hot, and the schematic-style layout puts them on the same piece of copper-clad. The heaters can also cheat: if their current disturbs the input's ground reference, the offset jumps the moment the switch closes, and students will learn the wrong lesson. The effect they see should creep in over seconds.

The gain-stage node is high impedance and I am asking for a big post on it. Please don't solve that by leaving the post off.

Topology, heater type, thermal separation and link style are up to you. I would sooner have a plain circuit that can be explained on one whiteboard than a better amplifier.
