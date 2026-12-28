# Half-metre PAR bar for use under a crop canopy

A single light sensor under a tomato canopy reports either a sun fleck or a shadow, and neither is the answer I need. I run lighting trials in two glasshouses and want a bar that averages over half a metre of row. Sixteen photodiodes, one board, one cable to the logger.

**What it measures**
- Photon flux from 400 to 700 nm (PPFD), 1 to 2500 µmol/m²/s, winter dusk to full summer sun.
- Within 5 % or 1 µmol/m²/s, whichever is larger, after calibration in my lamp box.
- One sensor in full sun with fifteen in deep shade is a normal reading here, and the average must still be right.
- Some bays have red/blue LED fixtures dimmed by PWM, anywhere from 200 Hz to 20 kHz. The reading must not depend on the dimming frequency.

**Optics (my side and yours)**
- I glue a 10 mm diameter cap, holding an opal diffuser and a 400-700 nm filter, over each photodiode. Nothing else can sit inside that circle.
- The photodiode is your choice, but it has to count photons evenly. Many common silicon types are nearly blind at 450 nm, and "ambient light" types follow the human eye; both read LED light badly.
- With a 7 mm² silicon diode behind my cap I expect roughly 20 nA at 1 µmol/m²/s and 50 µA at 2500.
- Sensors at an even 30 mm pitch, all at the same height. Nothing between the caps taller than 2 mm, or it will throw a shadow at low sun.

**Mechanics**
- The board slides into an aluminium channel: 12 mm wide at most, and no longer than 495 mm because my assembler stops at 500. Underside parts may be 3 mm tall.
- Bare laminate this long arrives bowed, so it needs fixing along its length. Between -10 and 55 °C the aluminium grows about a quarter of a millimetre more than the board does; please don't let the solder joints take that up.
- I fill the channel with clear urethane after testing. Calibration therefore has to happen through the cable.

**Cable and power**
- SDI-12 only: supply, ground and data on three solder pads at one end, up to 60 m of cable, several bars on the same bus.
- 9.6 to 16 V from the logger's battery. Under 0.3 mA idle and under 10 mA while measuring, with a result within two seconds.
- Return the mean, minimum and maximum, and all sixteen values on request.
- The cable shares a tray with pump and vent motor wiring, and people plug it in live, so it should survive static, reversed supply and 24 V on the wrong wire.

**What worries me**

At the dark end each diode gives tens of nanoamps, and on a board this narrow those signals run alongside supply and digital lines, possibly for half a metre. The air is close to saturated and fertiliser salts get everywhere. Ten megohms of damp film with a volt across it leaks 100 nA, which I would read as 5 µmol/m²/s of light that isn't there. The urethane helps only if the board underneath it was clean and dry, so please don't rely on it alone.

How the sixteen signals are amplified, combined and digitised is up to you, and so is the controller. No display, radio or logging needed.
