# Four-output load supervisor for a solar radio hut

The box that power-cycled our hilltop radios died; unplugging a frozen modem is a three-hour drive.

The new one feeds four loads from the battery. Banks are 12, 24 or 48 V, so 10 to 60 V with charger surges to 80 V, and somebody will connect one backwards. Each output needs 5 A, 12 A for all four, and a shorted load must not disturb the others. The router has about 2200 µF across its input; charging that welded a relay in the old box.

Each load gives a heartbeat, either a contact or a 3 to 30 V pulse. If it stops, that load goes off for 15 seconds. After three failed tries, leave it on and report. I also want commands and status over RS-232 from a satellite terminal, load current to about 5 % above half an amp, and loads shed in a set order as the battery sags, without chattering.

It must never be why the site is dark. Outputs hold their state through a firmware crash, reset or update. If its own supply or processor dies for good, all four loads end up on, even if that runs the battery flat.

Winter sun is thin: its electronics get 100 mW, besides load-path losses. The hut sees -30 to 60 °C, no fan. Screw terminals; every load shares battery negative through the mast.
