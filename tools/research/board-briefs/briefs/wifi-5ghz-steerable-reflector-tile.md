# Steerable 5 GHz reflector tile, 16 by 16 cells

A flat panel can bend a Wi-Fi signal around a corner without amplifying it, and several of the research groups we build measurement gear for have asked for one. The tile is an array of 256 printed patches. Each patch has an RF switch that flips the phase of its reflection by about half a cycle, and choosing which patches flip steers the reflected beam. It is set from a laptop or left on a tripod running from a battery.

**RF**

The band is 5.15 to 5.875 GHz, one linear polarisation, one bit of phase per cell. A published FR-4 tile with a 20 x 13 mm cell is our reference. It achieved the ideal 180 degrees at 5.53 GHz but only 92 degrees at the top of the band, and lost 5.2 dB at its worst frequency. We'd like at least 120 degrees between states across the whole band and no more than 6 dB of loss, at normal incidence. If FR-4 can't do both, tell us what you traded away. Low-loss laminate over this area is outside our budget.

Uniformity matters as much as the average. Every cell must be built the same, including those on the edges, and board thickness and dielectric constant will vary between batches.

**Tiling**

Tiles mount edge to edge in both directions and the cell spacing must carry on across the joint. So the cells run right to the outline, and connectors, mounting and cables all live on the back. We expect about 320 x 208 mm with the reference cell. You may change the cell, but keep the spacing in both directions below half a wavelength at the steering frequencies we use. Only copper on the front, please.

**Control**

- USB-C to a laptop: power, data and charging.
- Bluetooth Low Energy for battery use. The panel is a sheet of metal as far as that antenna is concerned.
- A new pattern should reach all 256 cells within 5 ms and change over everywhere at the same moment, with no garbage pattern in between.
- A 3.3 V sync input and output on a small locking connector, so a group of tiles can switch together.
- We need to read back what was loaded.

**Power**

A single 2000 mAh lithium-ion cell plugs into the back and must hold a static pattern for 48 hours. RF switches of this kind draw something like 0.1 mA each, so the array dominates the budget. Charging from a 5 V, 1.5 A port in an evening is fine.

**What makes it awkward**

Behind each cell, in a small rectangle, sit the switch, its tuning line, its decoupling and its share of the control wiring. The tuning line is live at 5 GHz, so a control trace or a capacitor in the wrong place detunes that one cell, and the damage repeats 256 times or, worse, differs from cell to cell.

Cell geometry, layer count, switch, control chain and processor are your choice. It should be made on a normal four or six layer process with parts on one side only. We'll do the electromagnetic simulation of the cell with you before ordering, so give us a drawing of one cell with its tolerances. Enclosure, tripod mount and beam-pattern software are ours.
