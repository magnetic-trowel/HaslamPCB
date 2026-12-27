# LTE replacement tile for boards built around a SIM900

About sixty irrigation controllers and gate monitors on local smallholdings are about to go silent: every one has a SIM900 soldered to it, and our 2G network is being switched off. Our repair club can lift the old module with hot air. We need a tile that members can solder by hand onto the same 68 pads, so that the host board believes nothing has changed.

The SIM900 is 24 x 24 mm with 17 pads a side at 1 mm pitch, and its hardware manual gives the land pattern and pinout. The tile should have castellated edges to match and sit flat on the host, with no parts underneath. On every host we've opened, the board is bare for 6 mm beyond the edge with pads 35 to 51, so the tile may overhang there and nowhere else. Our hosts use no signals there.

Choose a small LTE Cat 1 bis module covering European bands 3, 8, 20 and 28; some are only 18 x 16 mm. Our volunteers will handle AT command changes. In hardware we need:

- the main serial port at the old 2.8 V levels, up to 115200 baud; some hosts drive it from 3.3 V logic
- power key, reset and status behaving as before
- the 2.8 V output pad, which a few hosts load with 10 mA of pull-ups
- the SIM lines, going to the host's existing card holder
- the antenna pad, feeding the host's 50 ohm track (LTE antennas are ours)

Voice, keypad and display pins can stay unconnected. Bring the modem's USB out to test points for firmware updates.

Power is the part that worries me. Host rails measure anywhere from 3.9 to 4.4 V. The SIM900 tolerated up to 4.8 V, but the small LTE modules we looked at stop at 4.3 V and reset if the supply dips below 3.4 V. They want a source good for 1.5 A. The hosts were built for 2 A bursts, but their capacitors are ten years old.

All of this crosses between two footprints in a strip a few millimetres wide, with the transmitter beside the SIM and serial lines. It lives in outdoor boxes, -20 to 60 °C.
