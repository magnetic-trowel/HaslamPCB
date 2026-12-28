# Feed network and amplifier for our slope-monitoring GNSS antennas

Eleven GNSS receivers on steel posts tell us whether a quarry face is moving. About twice a year one of the bought antennas fails, which means a climb with ropes, and we get no data until someone goes up. We now make our own stacked ceramic patch elements and need the board that bolts underneath.

The element has four 1 mm feed pins, equally spaced on a 25 mm circle, all four carrying both bands: 1164-1254 MHz and 1559-1610 MHz. The board must sum them in 0, 90, 180 and 270 degree steps for right-hand circular polarisation, then filter and amplify into one 50 ohm coax. We measure movement in millimetres, so what I care about most is that the phase centre stays put whichever way the satellite lies. Across both bands I'd like the four paths matched within 1 dB and 8 degrees after the intended steps. Repeatability from board to board matters too, because we apply one calibration to all of them.

- Noise figure under 3 dB from the pins to the connector, combining losses included.
- 30-35 dB of gain, since the cable to the cabinet is 30 m and loses about 15 dB.
- Power comes up the coax: 5 V nominal, 4.5 V at the worst post, and 12 V from two older receivers. 100 mA at most.

The trap is on our own post. A cellular modem sits half a metre away and transmits from 1710 MHz up. I reckon that puts about -10 dBm into the element, and the antennas must keep tracking while it does. Filtering in front of the amplifier costs noise; filtering only behind it may be too late. That trade is yours.

The board is round, 70 mm, with the centre and edge kept usable for mounting screws. Its top face is the element's ground, so parts go underneath, no taller than 5 mm. The output is a female SMA, which may stand taller. Posts see -25 to 60 °C, condensation, and lightning close enough to put surges on the cable; I don't expect it to survive a direct strike.

We can hand-solder a few special RF parts if the assembler doesn't stock them. Radome, element and receiver are ours.
