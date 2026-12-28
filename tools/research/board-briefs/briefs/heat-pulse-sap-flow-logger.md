# Sap flow logger that asks the tree how thirsty it is

An apple or walnut tree short of water shows it in its sap flow well before its leaves. We want a logger, one per tree, that is strapped on in April and read through the summer. It is for the eleven orchards of a growers' club and an evening class at the agricultural college. If it works, people will stop irrigating by the calendar and water when the tree's own flow starts to sag. We will order the boards assembled and make the needles ourselves.

The method is the heat ratio one. Three steel needles go into the trunk in a vertical line, 6 mm apart. The middle one is a heater. The ones above and below hold thermocouples, and after a short pulse of heat you compare how much each has warmed. If sap is moving, the upper one warms more. The logarithm of the ratio gives the velocity.

**What the needles look like electrically**

- Heater: a nichrome coil of about 16 ohms (ours come out between 14 and 18). It needs 40 J, delivered within 8 seconds.
- Two sensing needles, each with two type T junctions at different depths, so four thermocouples in all. The junctions are insulated from the steel, but sap gets everywhere and I would not trust that insulation after a month.
- Leads are 1.5 m long and land on screw or spring terminals that a cold thumb can work.

**What we need to resolve**

Between 60 and 100 seconds after the pulse, both sensing needles sit roughly 1.2 °C above where they started when there is no flow. A velocity of 0.1 cm/h, a tree at night, makes a difference of only 8 thousandths of a degree between them. At the fast end, about 45 cm/h, the lower needle warms by as little as 0.05 °C. So I am asking for noise of 0.002 °C or better on each junction once the readings over that 40 second window are averaged. For type T that is about 80 nanovolts. Absolute temperature hardly matters; half a degree is fine. What matters is that nothing moves for two and a half minutes, from the baseline just before the pulse to the end of the window.

That is where our breadboard failed. It had good amplifiers and still wandered by several hundredths of a degree after every pulse. We think warmth from the heater circuit crept across the board to the thermocouple ends, one before the other. Sun on one side of the box did the same thing more slowly. And a damp trunk joins all three needles together electrically, whether we like it or not.

**Running it**

A reading every 30 minutes, day and night. Take a baseline for 30 seconds, fire the pulse, record all four junctions about once a second until 100 seconds after it ends, then sleep. Keep the raw curves as well as the computed result, because the students will want to argue about them; a full 120 days should fit on the board. Measure the energy that actually went into the needle, to 3 %, and end the pulse on energy instead of time so that a sagging battery or a different coil does not change the dose. If the firmware hangs with the heater on, the hardware must cut it by itself within 10 seconds. A cooked ring of bark can kill a young tree.

Members collect data by walking up with a phone, so Bluetooth Low Energy, and any well-supported module with a certified antenna will do. The clock should hold to a couple of minutes over a season. One button should wake it for a test reading.

**Power**

Four loose 18650 cells of about 3.4 Ah in holders, taken home and charged in a shop-bought charger, so no charging on the board. I want six weeks between changes. The heat alone uses about 0.53 Wh a day, so keep the total under 0.75 Wh a day. How the cells are arranged and how the heater is fed from them is up to you. Someone will put a cell in backwards or mix a flat one with three full ones, and that must not end in smoke or a ruined cell.

**Where it lives**

A sealed box about 160 x 100 x 60 mm strapped to the trunk at chest height, cells included, with cable glands along the bottom. It gets sprinklers, dew, ants and full afternoon sun, from -5 to 50 °C. The needle leads are short, but they go into the tallest wet thing in the field, so expect static and nearby lightning.

I would rather spend a bit more on the board than have members calibrating. A quick check with all junctions in one glass of water should be the only ritual.
