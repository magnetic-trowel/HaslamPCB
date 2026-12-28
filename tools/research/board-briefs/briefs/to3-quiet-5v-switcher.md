# Cool-running stand-in for a TO-3 5 V regulator

The LM323K regulators in my early-eighties computers and floppy drives cook everything around them. I want a small switching board that bolts on where the metal can was: same two pins, same two bolts, no changes to the machine. Ground is the can, so the bolts are the only return path.

It gets rectified, barely smoothed mains-transformer DC: 8 V at the bottom of the 100 Hz ripple on a bad day, 18 V lightly loaded. Out comes 5 V within 2 %, 3 A all day with 4 A for a second as drives spin up. No airflow, 50 °C inside the case. I'd like under 2 W of heat at 3 A.

The catch is noise. The same 5 V feeds composite video and a floppy read amplifier working on millivolts, so I'm after under 5 mV peak to peak, spikes included, and nothing nasty sent back up the input. I can't tell you how far away the original capacitors are.

Stay inside the TO-3 flange outline, though you can bulge to 30 mm across the middle. There's 12 mm of room above, and I can put 3 mm metal spacers under the bolts.

If it dies, it must not put 18 V on chips nobody makes any more. The datasheet pin drawing doesn't say which side it's seen from, so please check.
