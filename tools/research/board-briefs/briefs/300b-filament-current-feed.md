# Quiet current feed for a 300B filament

I'm building a pair of single-ended 300B amplifiers and want one board per tube to heat the filament. In this tube the filament is also the cathode, so whatever the supply does ends up in the loudspeaker.

- **In:** a dedicated 9 V AC transformer winding, 50 Hz, mains ±10 %, not yet ordered, so tell me its current rating. Rectify and smooth on the board.
- **Out:** 5 V at 1.2 A DC, regulated as a current, within 2 %, over 30 cm of wire.
- **Ripple:** under 1 mV RMS across the filament. No switching converter, please.
- **Floating:** the tube is self-biased, so the whole circuit rides about 75 V above chassis. From *either* end of the filament, the board and winding should look like several kilohms or more to ground across the audio band. My last regulator behaved well at one end and hung the transformer's capacitance on the other, and the treble went soft.
- **Start:** a cold filament is close to a short. Never exceed 1.3 A, and survive the first seconds.
- **Tube pulled out while running:** no damage, and no thump of current when it goes back in.

Expect 8 to 10 W of heat, inside a chassis at up to 50 °C. You can use the 3 mm aluminium top plate as a heatsink, but it is earthed.

Through-hole parts where possible.
