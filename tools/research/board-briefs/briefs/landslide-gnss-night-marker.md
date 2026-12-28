# Landslide marker, one GNSS hour a night

Here is the node we discussed. A dozen get bolted to boulders on a slow slide, two hours' walk from the road, and should last two winters alone.

**The job**

Every night it logs raw data from a u-blox ZED-F9P for one hour at 15-second epochs (about 0.5 MB), then uploads it over LTE-M. We process it against our base station and expect to see 10 mm of movement. That relies on every session being alike, so keep supply noise, self-heating and modem activity out of that hour.

A tilt sensor stays awake all day. A sudden change of 0.2 degrees should reach us within five minutes, whatever else is happening. Keep a year of sessions on board for when coverage fails.

**Power**

5 W, 6 V-nominal panel and a single 3.2 V, 12 Ah LiFePO4 cell. The panel can be under snow for six weeks at -20 °C, and I want the nightly hour to continue through that. After that, skip nights but keep the tilt alarm. The cell must never be charged below freezing, and a flat one must recover by itself when the sun returns.

**Outside**

The active GNSS antenna (3 to 5 V) is on a mast with 2 m of coax, the LTE antenna on the lid, the panel on 3 m of cable. Expect lightning nearby. -30 to +60 °C, sealed box.

The rest is yours.
