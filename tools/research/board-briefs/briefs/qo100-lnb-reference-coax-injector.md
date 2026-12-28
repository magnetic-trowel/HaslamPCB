# 25 MHz reference and power injector for a QO-100 dish

The TV LNB on my QO-100 satellite dish has had its crystal removed so that it accepts an external 25 MHz. I need the box for the shack end of one 20 m, 75 ohm coax: DC and the reference go up, the received signal comes down.

The LNB multiplies the reference by 390 to make its 9750 MHz oscillator, so the 10489.5 MHz narrowband segment arrives at 739.5 MHz, with the wideband segment above it up to 749.5 MHz. The same factor adds 52 dB to the reference's phase noise. I want -130 dBc/Hz at 1 kHz offset, with the supply loaded.

Connections:

- LNB: F connector
- Receiver: SMA, 50 ohm, no DC
- 10 MHz input: SMA, 50 ohm, 0 to +13 dBm, from my GPS-disciplined standard
- Power: 11 to 15 V battery bus

The 25 MHz must be phase-locked to the 10 MHz when that is present. When it goes away, the box should carry on from its own oscillator within 1 ppm, which is already 10 kHz at the dish. Losing it must not throw me off the segment. I want a light for lock. Send the LNB a sine of roughly +7 dBm, adjustable at build time.

LNB supply is 13 V or 18 V by switch, which selects polarisation, at up to 300 mA. The LNB also listens for a 22 kHz tone on its supply and changes band if it hears one, so ripple near there is worse than untidy. Shorted and hot-plugged coax is routine; a lightning arrestor sits at the wall.

The 29th and 30th harmonics of 25 MHz land at 725 and 750 MHz, either side of what I want to hear. Keep each below -80 dBm at the receiver port. The 10 MHz has a harmonic at 740, right in band: below -100 dBm for that. The 25 MHz itself: below -40 dBm. Loss from LNB to receiver: under 2 dB across 739 to 750 MHz.

It lives in a diecast box, in a shack at 5 to 35 °C. If your PLL needs a microcontroller to load registers, let it go silent afterwards. Filters, PLL and supply topology are up to you.
