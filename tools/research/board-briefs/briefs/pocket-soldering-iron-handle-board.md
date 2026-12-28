# Controller board for a pocket soldering iron, all inside the handle

We make repair tools and want our own handle-sized iron. This board is all of the electronics.

**Envelope.** The handle is 100 mm long and 11 mm wide by 14 mm high inside. The tip cartridge plugs into contacts at the front, both power inlets are at the rear, and the display and two buttons face up under the thumb.

**Tips.** The common pen-iron cartridges, nominally 6.2 or 8 ohm. Heater and thermocouple are in series on the same two contacts. The thermocouple gives roughly 27 µV/°C at working temperature.

**Power.** Either USB-C, using the best USB-PD voltage up to 20 V, or a 5.5 x 2.5 mm barrel jack at 12 to 25 V, often fed from a tool battery. Peak heater current is about 4 A. People will plug in both, and neither source may ever feed the other. A common 60 W charger allows 3 A at 20 V, and a 6.2 ohm tip would take 3.2 A; the iron must run from it without tripping it.

**Behaviour.** From cold to 320 °C in under 15 s with a 6.2 ohm tip on a 65 W USB-C charger. Tip temperature within ±5 °C at rest after a one-point calibration. It sleeps when left still and wakes when picked up. If firmware hangs, the heater must go off by itself.

**User interface and firmware.** A 0.69 inch 96 x 16 OLED on its flex tail, and firmware updates over the same USB-C port. Any mainstream microcontroller; we write the code.

Reading the tip temperature is tricky twice over. The amplifier sees the full supply voltage whenever the heater is on, then has to settle to tens of microvolts in the short gap before the next pulse, and longer gaps cost heating power. And the thermocouple only measures relative to where its contacts meet the board: that spot is warmed by the tip, while the power parts and the user's hand warm the rest. An error there is an equal error at the tip.

The plastic handle has no vents, so it must stay comfortable to hold after half an hour of continuous work.

Input selection, heater switching, sensing scheme and layer count are up to you.
