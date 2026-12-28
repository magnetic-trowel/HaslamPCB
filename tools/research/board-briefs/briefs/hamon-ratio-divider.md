# Self-checking 10:1 and 100:1 ratio divider

I have a good 10 V reference and no way to trust anything at 1 V or 100 mV. This is a passive box that divides by exactly 10 and exactly 100, and proves it to me using the Hamon trick: resistors compared as a parallel group, then used as a series string, so their first-order mismatch drops out. No supply, no active parts. I'm a home metrologist with a 6.5-digit meter, which will be the null detector.

**Ratio**
- 10:1 and 100:1 from the same input, normally 10 V, up to 30 V with relaxed accuracy.
- Within 2 ppm at 10 V for 24 hours after a self-check, room held at 23 ± 2 °C. On the 100 mV output 1 ppm is only 100 nV, so I'm not asking for more.
- Loading: my meter is above 10 GΩ on these ranges but leaks up to 30 pA. Total resistance is your choice; it trades that error against contact resistance.

**Self-check**
- Done entirely with front-panel controls, the 10 V source and the meter. Any other bridge arms needed should be on the board, and must not need to be accurate themselves.
- Each ratio needs a trim settable to 0.2 ppm, with enough range for the resistors you pick, that doesn't drift when knocked.
- Tell me what voltage to use for the check. The resistors dissipate very differently in parallel and in series, and a warm resistor is a different resistor.

**Contacts**
- This is where simple versions fail: 10 milliohms of switch contact in the wrong leg of a 3 kΩ resistor is already 3 ppm. Good switches or screwed links on the front are both acceptable. Repeatability matters more than convenience.

**Build**
- Matched networks (LT5400 class) or good discrete foil/film parts, about 100 dollars of resistors at most.
- Copper binding posts for input, both outputs and guard, through-hole, on one edge.
- A soldered-down shield can over the resistors, draught-proof. No oil.
- Two layers preferred.

Watch the junctions between unlike metals. A few hundredths of a degree across one is about 100 nV. I will reverse the input to cancel whatever is steady, but not what wanders while I touch the knobs.
