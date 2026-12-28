# 48 V soft-start inlet for machines run from a USB-C charger

Small CNC machines and heated printer beds come with a big metal power supply that my customers keep asking me to lose when I refit them. A 240 W USB-C charger will do the job. What I need is the bit in between: a module I can screw into any machine that takes the charger lead at one end and gives me 48 V on two screw terminals at the other.

It has to ask the charger for 48 V at 5 A and take nothing less. If somebody plugs in a laptop charger, or uses a cable not rated for 240 W, the output stays dead and a red light tells the customer the charger or cable is wrong. Green means 48 V is on. No PC to set it up, no buttons, and it must come up on its own every time the power does.

The machines have up to 2200 uF of capacitors sitting across the 48 V rail, which a charger will treat as a short circuit. Bring them up gently, within a second or so, then get out of the way and carry 5 A all day inside a closed 50 °C cabinet with no fan. Filled, they hold about 2.5 joules, and whatever does the limiting has to survive every start, hot or cold. If the output is shorted, or the machine is already pulling hard at switch-on, it must give up safely and not cook. Give me a contact or open-collector signal, good for 24 V and 50 mA, that tells the machine when it may start drawing.

People will yank the lead with the bed on full. The lead then kicks above 48 V, and the connector's data pins sit right beside the 48 V ones, so a crooked pull can put one onto the other. That should not kill it. Nor should the machine's capacitors, or a motor slowing down, push power back out to the bare plug.

USB-C goes on one short edge to poke through a panel, with screw terminals for 2.5 mm² wire on the opposite edge and four M3 holes. No USB data needed.
