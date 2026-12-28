# Bearing temperature puck for a wagon axle end, run by the wheel's own rotation

A failing axle bearing on a freight wagon gets hot, and trackside detectors catch some of them, but they are far apart and a bearing can go in between. A friend who maintains wagons wants to try a puck bolted to the rotating end cap of the axle that reports temperature over Bluetooth to a reader box on the same wagon, up to 10 m away. No wires, because wiring on wagons gets torn off and opens a certification argument. No battery either: nobody will go round changing them. It's a trial for trend data, not a safety system.

My plan for power: the board is a disc that turns with the wheel. Behind it, on a spindle through the middle, hangs a round plate, weighted on one side, carrying 16 neodymium discs, 12 mm across, poles alternating, evenly spaced right round a 76 mm circle. Gravity holds it more or less still. Coils on the board sweep past the magnets. I'm making the weight, spindle and housing. The board carries the coils (printed, or small wound ones, you decide) and everything else.

The wheels are 0.92 m in diameter, so 5 km/h is about half a turn a second and 100 km/h is nearly ten. With a rough set of coils, about 100 ohms in total, I'd expect around 0.6 V peak at 4 Hz at walking pace and 12 V peak at 77 Hz at full speed. That is what worries me. At the bottom there is under half a milliwatt to be had. At the top there's far more than we can use, all day long, and wherever we burn it off is a few centimetres from the thing measuring temperature.

What I'd like:

- From completely dead, first report within three minutes at a steady 5 km/h.
- A temperature every 10 seconds while rolling. After a good run, keep reporting for 20 minutes once the wagon stops, since that's when the heat soaks through.
- End cap temperature from -30 to +150 °C, within 2 °C, using a sensor pressed against the metal on a short lead. Also the board's own temperature, since the rise over ambient is what matters.
- Each message carries an ID, both temperatures, the storage voltage and rotation speed.

The disc is 110 mm across at most, with a 12 mm hole in the centre for the spindle and three M4 screws near the rim. The magnets pass about 2 mm from one face, so nothing but coils can stand on that side where they sweep. The other face has 12 mm under a plastic cover, with the steel end cap just beyond the magnet weight. That much steel and magnet can't be good for an antenna.

My housing keeps the board between -30 and +85 °C, but expect water, brake dust and constant vibration, with 100 g knocks when the wheel hits a rail joint, on top of nearly 20 g outward at speed. I don't trust tall parts, coin-cell-style capacitor holders or connectors in there. It'll be potted, though the potting has to stay clear of the weight.

I know Nordic's Bluetooth chips a little, so one of those would help me with the firmware, and I need programming pads I can reach before potting. The rest is open.
