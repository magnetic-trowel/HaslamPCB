# 5.1 V, 6 A car computer supply that rides through cranking

A reboot at every engine start, a flat battery after three weeks parked, and AM radio drowned in noise: those are the usual failures when a computer goes into a van or an older car. I want one supply board that ends all three. The load is a Raspberry Pi 5 class machine, a touchscreen and a few USB devices.

**Vehicle side**

- Permanent 12 V battery feed, through a 15 A fuse the installer fits near the battery, plus ground
- Ignition/accessory sense wire. It may drop out during cranking, and it carries the same transients as the battery feed

**Computer side**

- 5.1 V, 6 A total: a two-wire feed for the computer (5 A peak) and another for the screen and USB hub (2 A peak), never more than 6 A together. Locking connectors, please
- 3.3 V logic: an "ignition is off" output to the computer, and a "safe to cut power" input from it

**What the input does**

| Condition | Board terminals | Expected behaviour |
|---|---|---|
| Normal | 9 to 16 V | full output, continuously |
| Cranking | falls within 5 ms to 3.5 V for 50 ms, then 6 to 7 V with ripple for up to 10 s | full output, no reset |
| Jump start | 26 V for a minute | full output |
| Clamped load dump | 35 V for 400 ms | full output |
| Unclamped load dump, old alternator | 90 V peak, about 1 ohm source, 400 ms decay | may switch off, must recover undamaged |
| Battery connected backwards | -14 V indefinitely | no damage, fuse intact |

The usual fast inductive spikes come on top of that.

The output should stay between 4.9 and 5.25 V at the connectors, including a 1 A to 5 A load step in the middle of a crank. Delivering 30 W from 3.5 V means drawing roughly 10 A. I don't want to pay for that ability in heat or noise the rest of the time.

When the ignition goes off, tell the computer, wait for its signal, two minutes at most, then cut the 5 V. If the ignition returns during the wait, the computer must still end up running. Once parked, the whole board may take 100 µA from the battery at 12.6 V. That includes reverse protection, surge protection and ignition sensing, which is where the last supply I tried wasted most of a milliamp.

It lives in the cavity behind the head unit, with the AM antenna lead sometimes lying across it. Reception from 530 to 1710 kHz must sound the same with the board running as with it unplugged, on weak stations too. Noise sent back up the battery wire reaches the radio just as well as noise radiated from the board.

The cavity reaches 70 °C in summer with no airflow. I can offer a flat aluminium bracket under the board as a heat path. The space is 110 x 75 mm and 25 mm high, with vehicle wires at one short end and computer wires at the other.

Switching frequencies, converter arrangement and whether the shutdown logic is a small microcontroller or plain hardware are your decisions. The output must survive a short circuit. I don't need USB-C power negotiation.
