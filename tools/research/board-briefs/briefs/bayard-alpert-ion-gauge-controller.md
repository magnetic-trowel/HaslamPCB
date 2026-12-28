# Controller for second-hand hot-filament vacuum gauges

Used ion gauge tubes cost next to nothing, glass ones and bare flange ones, all the ordinary Bayard-Alpert sort. Working controllers for them are scarce, and the old ones are tired. For the pumps and small chambers I rebuild, I want a board I can put in a box, plug a tube into and trust.

What the tube wants:

- **Filament:** up to 6 V and 5 A, DC. Every tube is different and a cold filament is close to a short, so it needs bringing up gently.
- **Grid:** +180 V to chassis.
- **Filament bias:** the filament sits at +30 V to chassis.
- **Collector:** the thin wire in the middle, held at chassis potential. The current coming out of it is the reading.

The filament heat has to be adjusted continuously so that the electron current from filament to grid holds steady. I need to choose 0.1, 1, 4 or 10 mA, held within 1 %. For a normal tube, at 1 mA the collector gives about 10 pA at 1e-9 Torr and 10 µA at 1e-3 Torr. I want that whole span without touching a knob, good to 3 % of reading over most of it and 10 % at the 10 pA end. A few readings a second is plenty, slower at the bottom.

Ten picoamps is nothing. The grid is at 180 V a short way off, and a bit of flux or a damp film between the two will pass more current than the gauge does. The same board also pushes amps into a filament. I've had an old controller send me leak-hunting when it was only reading its own dirt, so I'd like some way to check the zero with the filament off and the grid voltage still on.

The other worry is burning filaments out. If pressure comes up past a limit I set, normally 1e-3 Torr, the filament must be off within 50 ms. That must work even if the processor has hung. Same again if the emission can't be reached, the filament goes open, or something shorts in the tube: shut down, stay down, and tell me which it was.

Power comes from a 24 V, 3 A desktop supply. On the back I need:

- a connector for the filament and grid leads, rated for the voltage and the amps, 3 m cable
- a BNC for the collector, on its own 3 m coax
- an interlock contact input, so my foreline gauge can forbid the filament
- one changeover relay, 24 V 1 A, that follows a pressure setpoint
- a 0 to 10 V output, 1 V per decade, for a chart recorder
- USB for logging and settings

On the front, a small display module on a lead showing pressure in Torr or mbar, a knob to work the menu, and a plain lamp that lights whenever the 180 V is live. If the tube cable is unplugged, the 180 V must go off.

The chamber is bolted to earth, and so is the collector's return through it. Plugging in a laptop must not shift the reading.

It lives in a workshop, 10 to 35 °C, sometimes muggy. The board should fit within 160 x 120 mm and stay under 35 mm tall. I can clean and seal an area if you tell me where. No degas, and no other gauge types. The circuit choices are yours.
