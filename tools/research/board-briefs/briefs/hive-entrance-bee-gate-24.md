# Hive entrance bee counter, 24 tunnels, full sun

**Purpose.** Count bees in and bees out, continuously, March to October. Beekeeper compares hives and wants to see robbing, swarming and forage loss as they happen. The unit clips over the entrance slot of a standard ten-frame hive. A logger under the hive stand already exists and does the storage and radio. This board only counts.

**Arrangement.** The PCB is the roof of 24 side-by-side tunnels, component side down. A moulded black plastic comb below it forms walls and floor. Tunnel pitch is 14.5 mm, clear width 10 mm, clear height 8 mm. Every bee walks through under the board. Each tunnel gets two optical sensing points along its length, 5 to 6 mm apart, so the order of events gives direction. That makes 48 channels. Bouncing light off the bee and shining it across the tunnel are both acceptable. If walls need pockets for parts, say so and the comb will be changed.

**Board envelope.** 370 mm long maximum, 45 mm deep maximum. Nothing in a tunnel may project more than 2 mm below the board or leave an edge a bee can snag on. Connector and any tall parts go at one end, outside the last tunnel. Low parts, up to 8 mm, may also go on the top face under the lid.

**Counting**

- Bee length 12 to 18 mm; speed from stationary to about 0.15 m/s. At top speed the gap between the two sensing points is crossed in roughly 35 ms, so each channel needs about 200 looks per second.
- Hourly in and out totals within 5 % of a video count, up to 10,000 crossings an hour over all tunnels.
- A bee that enters, stops, and backs out counts as nothing. Guard bees will stand in a tunnel for minutes.
- Neighbouring tunnels are often busy at once. No false counts from next door's light.

**Sun.** This is where the last unit failed. The hive faces south-east. For an hour after sunrise direct sun shines straight down the tunnels, and leaf shadow flickers across them. Detectors sat saturated and counts were rubbish until about nine. The new one has to count properly through that hour, flicker included. Dark board finish please; a shiny or light one sends the emitter light straight back.

**Dirt.** Wax and propolis film builds over weeks. Expect signal to fall to a third before anyone wipes it. The logger must be able to read raw level per channel, so drift can be tracked and a blocked tunnel reported.

**Power.** 9 to 15 V from the logger's battery, up to 10 m of thin two-pair cable, about 2 ohm round trip.

| Condition | Average at 12 V |
|---|---|
| Daylight, counting | 8 mA or less |
| Night, answering polls | 0.5 mA or less |

Typical reflective parts want 20 mA in the emitter and take some 20 µs or more to settle, so all 48 lit together is about 1 A. When to light them, for how long and how hard is the designer's trade. Current drawn from the cable should stay under 50 mA at any instant. Emitter current runs the length of the same narrow board as the detector signals, which are microamps in a phototransistor, and it flows at exactly the moment those signals are read. Tunnel 24 has to read the same as tunnel 1.

**Data.** RS-485 half duplex, 19,200 baud, same cable as power. Up to eight hives share one line, so each unit needs an address that can be set by hand. Logger polls once a minute; counts must survive a missed poll. The message format is yours to define; I will write the logger side to match. A mains fence energiser runs along the apiary boundary, and cables get plugged in live and occasionally backwards.

**Controller.** Any low-power microcontroller with free tools. It scans, decides direction and answers polls. Programming header reachable with the unit off the hive. One small status LED on the outside end, not visible in the tunnels.

**Environment.** -10 to 60 °C on the board with sun on the lid. Condensation most mornings. Board gets a clear coating after assembly; the sensor parts must tolerate it. Unit is scraped and wiped with alcohol.

**Cost.** Two layers preferred. Sensors must be ordinary surface-mount stock parts, since there are 48 of them.

**Out of scope.** Radio, temperature and weight sensing, bee identification, the comb, logger firmware.
