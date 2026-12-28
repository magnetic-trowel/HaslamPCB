# String current monitor for a 1000 V rooftop combiner box

A solar string that has lost 5 % is invisible until someone opens the rooftop combiner box and clamps every cable. The monitors we have tried on the plants we maintain use Hall sensors with a 50 A range and 1 % of full scale accuracy. That is half an amp of doubt on a 10 A string: exactly the fault we want to see. This board should replace them, using shunts.

**Where it sits.** Eight string positives come from fuse holders on the DIN rail, pass through the board, and leave as one combined positive to the box's disconnect switch. Negatives are combined elsewhere; the board gets one thin, fused sense wire from the negative bar.

| Connection | What to expect |
|---|---|
| 8 string inputs | 15 A continuous, 19 A for minutes at a cloud edge, 6 mm² cable |
| Combined output | 120 A continuous, 150 A for minutes, bolted lug |
| Bus voltage | up to 1000 V DC between positive and negative |
| Surge arrester | one volt-free contact, opens when the cartridge is spent |
| Supply | 24 V DC from a cabinet up to 100 m away, 18 to 30 V at the box, 3 W at most |
| Data | Modbus RTU on RS-485, up to 32 boxes on one 1000 m line |

**Accuracy.** What we compare is one string against its neighbours. I need each current within 1 % of reading from 3 A up, after a factory calibration and across the box's temperature range. Readings once a second are plenty, but all eight must be averaged over the same interval, since passing clouds otherwise look like faults. Bus voltage to 1 % is enough. Report board temperature.

**The electrical situation.** The inverter has no transformer and the array is not earthed, so the positive bar can be anywhere up to 1000 V from earth, with the inverter's switching ripple riding on it. The shunts all live up there. RS-485, the 24 V supply and the arrester contact are wiring that technicians handle with the array live. The barrier between the two sides must count as reinforced insulation for 1000 V DC working voltage and withstand 6 kV surges. That includes whatever carries power across. Show me the creepage distances and the standard you took them from. Assume dust and morning condensation.

**When a string shorts.** The other seven feed it backwards, roughly 100 A, until its 25 A fuse opens. The shunt and the measuring input must survive that and still be in calibration. Moderate reverse current should be reported with its sign.

**Heat.** Air inside the box runs from -25 °C on a winter night to 75 °C on a still summer day, and there is no fan. Allow no more than 0.5 W per shunt. The combined current is a lot for circuit board copper; a bolted copper bar carrying part of it is acceptable if you find it is needed. All that warm metal sits beside signals where tens of microvolts count.

The space on the mounting plate is 260 x 130 mm, with 45 mm of height under the clear touch guard. Strings enter along one long side. Low-voltage wiring should come in at one end, well away from them.

Out of scope: fuses, arc detection, wireless, and switching strings off.
