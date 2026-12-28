# Replacement board for a sonic toothbrush handle

I have a drawer full of sonic toothbrush handles that died the same way. Water creeps in past the shaft, the board goes green, and a good motor ends up in the bin. I want a board that drops into the original frame and brings them back.

The drive coil, sprung magnet, charging coil, moulded button and stand all stay. Board and cell get replaced. The new cell is a bare AA-size (14500) lithium-ion, 3.7 V, 700 to 800 mAh, with solder tags and no protection of its own.

What I measured on a working one:

- The brush head swings at about 260 Hz. The original drives the coil from a full bridge, with a pulse one way, a gap, then a pulse the other way, about 4 V each.
- The coil is about 2.5 ohm and 1 mH. It averages about 300 mA from the cell while brushing.
- On the stand, the charging coil gives about 12 V of 80 kHz unloaded, more if the handle sits badly or the stand is a different one. Allow for 25 V peak. Loaded, it is good for about 1 W.

The magnet and spring are tuned. Drive them a few hertz off and they go feeble, and the right frequency differs between handles and moves when you lean on the teeth. I want the board to find the resonance and stay on it, anywhere from 230 to 290 Hz. The only clue is the voltage the moving magnet induces in the coil, a few hundred millivolts on the same two wires that carry the full drive. I'd also like the coil to tell when I'm pressing too hard, so the original's magnetic pressure sensor can go.

One button for on, off and strength, a soft start over a second or two, a stutter every 30 seconds, stop at two minutes. Four LEDs behind the existing windows, 7 mm apart, show strength, charging and low battery. Any cheap micro, programmed through bare pads.

Overnight charging is fine. But the handle lives on its stand for years, so it has to finish properly and then leave the cell alone. This is also a sealed tube with the cell lying against the board, and turning 12 V into 4 V the lazy way wastes twice what goes into the battery. No charging if the cell is below 0 or above 45 °C. The board also has to protect the cell from over-discharge, overcharge and shorts. Off the stand and switched off it should take less than 10 µA.

The frame takes a board 12 mm wide and 75 mm long. The moulded button presses 25 mm from the drive coil end, and the LED windows follow it down the middle. Parts can be up to 2.5 mm tall on the button side and 1.2 mm on the side facing the cell. The charging coil wires land at one end and the drive coil sits just past the other end, so the board lies between two strong alternating fields. Coil and cell wires are hand-soldered to pads.

Moisture will get in again. I'll coat the finished board, but the button and the programming pads can't be coated, and a damp film there shouldn't switch the brush on or drain the cell.

Factory assembly both sides is fine. Bluetooth and older nickel-cell handles are out of scope.
