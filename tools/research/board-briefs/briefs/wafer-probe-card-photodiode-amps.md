# Round probe card with photodiode amplifiers on the card

Hi,

We make small photonic test chips and have been probing them by hand, one needle at a time. I'd like one card that drops 24 at once.

**The mechanics, which come first**

The card is a 150 mm disc held by a clamp ring that covers the outer 8 mm on both faces, so nothing can sit there. In the middle is a 20 mm round opening. We look through it with a microscope and shine light down it, so it stays completely clear. The needles are ceramic blades that we solder on ourselves, on the wafer side, pointing inwards all around the hole. Each has a foot about 1 mm wide and 10 mm long. Their tips land on a straight row of 24 pads at 150 µm pitch.

Apart from the blades, nothing may stand more than 0.5 mm off the wafer side. On the upper side the objective comes down close: 5 mm maximum height within 40 mm of the centre, 15 mm beyond that. Cables leave from the upper side, towards the back of the station.

**The 24 needles**

| Count | Job |
|---|---|
| 4 | photodiode anodes, to be measured |
| 4 | photodiode cathode bias, 0 to 10 V |
| 8 | two on-chip heaters, up to 200 mA each, force and sense at both ends |
| 6 | general bias, up to 10 V, a few mA |
| 2 | substrate |

The heaters have separate sense needles because a tungsten tip can add an ohm or more, and that changes from one touchdown to the next. Along the row the pads run: substrate, heater 1, three general bias, photodiodes 1 and 2, photodiodes 3 and 4, three general bias, heater 2, substrate. Each heater is force, sense, sense, force; each photodiode pair is cathode, anode, anode, cathode.

**The measurement**

Each photodiode needs its own current-to-voltage amplifier on the card, because two metres of cable at these levels hasn't worked for us. The input should hold the anode at 0 V, within a millivolt. We want two ranges: dark current up to 1 nA, and lit current up to 10 µA. A 5 V logic line from our bench box selects the range. In the dark range I'd like to believe 1 pA, settled within a second. The lit range should settle in 10 ms. Outputs go to a data logger with ±10 V inputs through 2 m of cable.

One picoamp with 10 V on the next needle means ten teraohms between them, counting the board surface, the parts and whatever we leave behind when soldering blades. We replace blades every few months and wash the card in isopropanol afterwards, so everything on it must survive that with nowhere for flux to hide. The range selection worries me too, since whatever does it touches the most delicate node on the card. The microscope lamp is bright, and some parts respond to light.

**Power and connections**

The rack gives us a clean ±15 V, 100 mA per rail. Bias and heater currents come from our own source units; the card only passes them through. Connectors should lock; how you split the signals between them is up to you.

No processor, please, and nothing that switches while we measure. Amplifier choice, guarding, board material and layer count are your call. We're only building three cards.

Thanks!
