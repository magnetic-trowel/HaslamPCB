# Emergency conversion module for a teaching luminaire

An ordinary LED ceiling light becomes an escape light when a conversion module and battery are added. My second-year college students learn to do this, but the bought modules are sealed boxes: when one misbehaves, all I can say is "replace it". I want an open one with a published schematic that does the real job, so students can wire it and measure it. Ours hang in the training bay, not corridors, but follow the usual rules for emergency control gear: this is mains and 17-year-olds.

The mains side has permanent live, switched live, neutral and earth, 230 V ±10 %. Permanent live is what counts. If it falls away, the light must be on from the battery within half a second. Switching off at the wall is not an emergency. Treat the supply as failed somewhere between 138 and 196 V, without chattering in a slow brown-out.

The module sits between the fitting's existing LED driver and its LED string. In normal use the string runs from that driver, any make of constant-current unit up to 1 A. In an emergency the module drives the string at 4 W for three hours. Strings in our fittings run from 10 to 50 V and it should cope with any unaided. Nothing it generates may exceed 60 V, even with the LEDs unplugged.

The two sources must never be connected together, and a driver that has started up with no load can dump a nasty pulse into the string when it is reconnected. No visible flash and no dead LEDs, please, over a few thousand operations. Some cheap drivers are not isolated, so the string may be live with respect to earth in normal use, while the battery, lamp and button must always be safe to touch. The driver's mains feed may go through the module if that helps.

The battery is two LiFePO4 cells in series, 6.4 V and 3 Ah, with a thermistor and its own protection board, on a plug-in lead up to half a metre long. Three hours takes about 14 Wh of its 19, which leaves room for ageing. After a full discharge it should be ready again within 24 hours. The charger runs all year in a warm fitting: assume 50 °C around the board, and look after the cells. Students will plug the battery in and out with the mains on.

It tests itself: a few seconds every week and a full-duration test once a year, on the real LEDs from the real battery. A pass must mean that the capacity is there. After the long test the battery is empty, so ten fittings must not all choose the same night, and none should start a test soon after a real outage. One two-colour lamp shows healthy, testing, battery fault, lamp fault or charging fault. A push button starts a short test, and I need a way to demonstrate the annual test in a lesson. Results must survive a completely flat battery.

It has to fit the gear tray: 200 x 40 mm at most, no part taller than 20 mm, with mains terminals at one end and battery, lamp and button at the other. Driver and LED terminals go wherever safety wants them. I'd like a safety boundary I can point at, with meter test points on the low-voltage side.

Choice of controller, converters and switching devices is yours. No radio or central monitoring.
