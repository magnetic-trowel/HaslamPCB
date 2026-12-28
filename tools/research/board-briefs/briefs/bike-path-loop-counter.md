# Battery bike counter, two loops, one year unattended

Purpose: count bicycles on a shared path that has no mains and no official data. Output is hourly totals per direction, plus a rough speed. A volunteer visits once a year to change cells.

**Loops.** Two, one after the other along the path, each about 1 m long in the direction of travel, centres 1 m apart. Sawn into asphalt or taped under a rubber mat. Expect 100 to 300 µH each including up to 15 m of twisted lead-in. Pluggable screw terminals.

**Signal.** A bike moves the inductance by 0.02 to 0.1 %. Rain, sun on the asphalt and a parked van move it as much or more, but slowly or with a different shape. Must catch an aluminium-rimmed bike at 30 km/h, when each loop is crossed in about 0.12 s. Target 95 % of single riders counted, direction right, speed within 15 %. The loops sit close enough to couple; they must not pull each other or beat.

**Power.** Two D-size lithium thionyl chloride cells, 3.6 V, 19 Ah nominal each, holder on or off the board. Allowing for cold and ageing, budget 2.5 mA average for everything, radio included. These cells sag badly on the first heavy pulse after months of light load, so the daily transmission must not brown out the counter. They must never be charged, including when USB is plugged in.

**Data.**
- USB-C to a laptop: download, live loop signal for setup, firmware update. Board runs from USB when connected.
- One short LoRa message a day, 868 or 915 MHz build option, pre-certified module, antenna inside the plastic lid.
- At least 13 months of hourly totals kept through a cell change. Clock error under 5 minutes a year.
- Counts only. Nothing that identifies a rider or phone.

**Environment.** Sealed plastic box on a post, -20 to +50 °C, condensation likely. Nearby lightning will put surges on the lead-ins. Protection has to survive that without its own capacitance drifting enough with temperature to look like a bike.

**Open.** Excitation frequency, measurement method, processor, whether loops run together or in turn, how the detector sleeps between looks. Two layers preferred. Mains power, cameras and displays are out of scope.
