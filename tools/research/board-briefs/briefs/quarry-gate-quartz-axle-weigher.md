# Axle weighing board for quartz strips in a quarry gate

Every truck leaving a quarry is to be screened for overload as it rolls through the gate, without stopping. Flagged trucks go to the certified weighbridge.

Four piezoelectric quartz strips are grouted into the road, two under the left wheels and two under the right, the pairs 3 m apart. Each gives a little under 2 pC per newton. A tyre is longer than the strip is wide, so the strip never carries the whole wheel; wheel load comes from the area under the pulse multiplied by speed, and speed comes from the delay between the two pairs. The board has to capture the pulse shape honestly, not just its peak.

**Signal**
- Peak charge is about 2 nC for a light van wheel and 30 nC for a badly overloaded truck wheel. Leave headroom to 50 nC. Switchable ranges are fine.
- Trucks cross at 2 to 30 km/h. One wheel is on a strip for about 35 ms at the fast end and half a second at the slow end.
- Electronics should add no more than 1 % to a wheel's result over that whole span, light wheel at crawl included.
- Sample all four channels together, 5 kS/s or faster, with timing between strips good to 0.1 ms.

**Connections**
- Four strips on BNC, each through 40 m of buried low-noise coax, around 100 pF per metre.
- Two contact-closure outputs from existing loop detectors, which tell us a vehicle is present. Their 20 m wiring shares a duct with mains.
- 10/100 Ethernet to the cabinet's radio bridge to the office, for raw pulses and wheel loads.
- Removable storage for a week of traffic, because the office link fails often. Allow 300 trucks a day, raw data kept.
- 24 V DC from the cabinet supply, 18 to 30 V, under 10 W.

The conflict in this job is at the four inputs. For a van creeping over at 2 km/h, a stray current of only 50 pA already uses up our 1 %. Those same inputs are attached to long cables in open ground, on a hill with thunderstorms. They need to survive a 1 kV induced surge between cable and earth repeatedly, and most parts that would absorb one leak far more than 50 pA, especially hot. The last unit we tried had solid protection and could not weigh anything slower than walking pace.

Old cable makes it worse. After some winters in wet ground, insulation between core and shield can drop to about 20 megohms. That should not push a channel into its limit. Axles in a tridem group are only 1.3 m apart, so the baseline has to be found again between wheels, and nothing may reset in the middle of one.

We would also like to test a channel from the office, without a truck: inject a known charge, confirm the amplifier answers, and notice a cut or shorted cable.

The cabinet stands beside the road: -25 to +60 °C inside, dust, and condensation most mornings. We can coat the board, but tell us which areas must be kept clean and which must stay uncoated. Strip connectors go along one edge, with power, loops and Ethernet on the other side.

Processor, converter and amplifier choices are open, as is the way you divide protection between parts. Gross weight and vehicle classification are done in the office, not here.
