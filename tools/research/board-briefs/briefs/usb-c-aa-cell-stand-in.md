# USB-C power in the shape of one AA cell

This replaces the AA batteries in a clock, a toy, a string of lights or a portable radio that takes one or two cells. One position gets our board in a thin sleeve; the other, if there is one, gets a plain shorting dummy. The board therefore supplies the whole string: 1.5 V or 3 V, chosen before it goes in.

**Output.** Up to 1 A at either setting, within 5 % at the contacts. Input is nominally 5 V but may be 4.5 V at the end of a cheap cable. Toy motors stall and lamps start cold: limit the current and recover without help.

**Shape.** A real AA is 49.5 to 50.5 mm long including the button, and at most 14.5 mm in diameter. Ours, sleeve included, must stay inside that. The positive end needs a raised button at least 1 mm high and no wider than 5.5 mm, the negative end a flat contact at least 7 mm across. Battery springs press on both for years. A socket won't fit in a closed battery bay, so power arrives on a thin bought-in lead, two wires soldered to the board, with the USB-C plug and its identification resistors at the far end.

**Noise.** This is the hard part. In a pocket radio our board lies a few centimetres from the ferrite rod, and the radio draws only 10 to 100 mA. No whistle or hash should be audible on a weak station anywhere from 530 to 1700 kHz, at that light load as much as at full load.

**Heat.** The bay is closed plastic with no airflow. Keep losses under 0.5 W.

**Mistakes to survive.** Someone will leave a real alkaline cell in the second slot, then unplug the USB end. Selecting 3 V by accident could kill a one-cell clock, so the setting must be readable and hard to knock.

How the voltage is made and selected is up to you.
