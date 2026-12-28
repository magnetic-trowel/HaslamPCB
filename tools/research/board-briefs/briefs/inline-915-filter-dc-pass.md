# In-line 902-928 MHz filter with surge protection and DC feed-through

My LoRa gateway shares a rooftop with a cell site and goes half deaf whenever the site is busy. I want a small shielded box that screws into the antenna cable just before the radio, lets 902 to 928 MHz through in both directions, and keeps the cellular carriers out. It also has to take the static and nearby-lightning surges that come down the cable, and carry DC up to a preamplifier on the mast. I will build about twenty for others in the same position.

There is no supply for the box itself, no switching and no indicator.

**Signal path, measured connector to connector with the lid on**

- 50 ohm, SMA female at each end, on opposite short sides, one marked ANTENNA and the other RADIO.
- Loss across 902 to 928 MHz: 2.5 dB at most. Every dB here is range I don't get back.
- Match across the same band: VSWR 2:1 or better, 1.5:1 if you can manage it.
- Rejection relative to the passband: 28 dB from 700 to 800 MHz, 22 dB from 869 to 884 MHz, and 25 dB from 1.7 to 2.2 GHz.
- Between 884 and 894 MHz, and for the paging and utility carriers at 929 to 941 MHz, give me what the filter can do and tell me the number.

**Transmit**

The radio sends 22 dBm through the same connector in packets up to 2 seconds long, 10 % of the time in a busy hour. Now and then somebody transmits with the antenna unplugged. Neither may damage or slowly wear out the filter. Please check this first: most of the small 915 MHz filters I looked at are receive parts rated for 15 or 20 dBm.

**DC feed**

- 5 to 12 V, up to 300 mA, entering at the RADIO end on the centre conductor and leaving at the ANTENNA end. My injector limits at about 500 mA.
- No more than 0.3 V lost in the box.
- The path must not become a way round the filter for the frequencies I am trying to stop.

**Surge**

- Survive 1 kA, 8/20 µs, from the antenna centre conductor to the shell, repeatedly. Direct strikes are out of scope.
- What gets past the first protector must be harmless to the filter and to the radio.
- When the surge is over the protector has to let go, with the 12 V feed still connected.
- Slow static build-up on the antenna should drain away when no DC is applied, without loading the feed when it is.
- Nothing in the protection may clip or generate harmonics during a normal transmission.

**Box**

It will live in an unheated roof cabinet, -20 to 60 °C, hanging in the cable run with a ground lug to the cabinet. A soldered can or a small metal case is equally good. Keep it under 60 x 30 mm so it doesn't strain the connectors.

With this few parts, I expect energy leaking past the filter, through the air inside the can or along the shared ground, to set the real rejection. A 30 dB filter that measures 15 dB in its box is what I already own.

The filter type and arrangement are your choice, including using more than one. Two or four layers, whichever gets the numbers.
