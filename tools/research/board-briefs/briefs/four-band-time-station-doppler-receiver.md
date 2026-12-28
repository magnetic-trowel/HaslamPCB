# Four-channel Doppler receiver for shortwave time stations

Hello,

Here is what our volunteer group needs, and where we have been burnt before.

## What it does

WWV transmits on 2.5, 5, 10 and 15 MHz with carriers far more accurate than anything we own. By the time they reach us, the moving ionosphere has shifted them by up to a hertz or so. Logging that shift through sunrise, solar flares and eclipses is the whole point. We want one board that listens to all four frequencies at once, day and night, for months, in somebody's shed or attic.

It isn't a general-purpose radio. Nobody tunes it or listens to it.

## What I would call success

- Frequency error of the receiver itself below 1 mHz at 10 MHz, averaged over a minute. That is one part in 10^10.
- Every sample traceable to GPS time within 1 ms.
- Carrier strength good to 1 dB, on signals anywhere from about -115 to -40 dBm. Fades are data, so no automatic gain that moves by itself. Settable steps are fine.
- With the antenna input terminated, no false carrier above -140 dBm within 5 Hz of any of the four frequencies.

That last one is the hard part. Our previous set-up used a 10 MHz GPS-disciplined oscillator, and it received itself beautifully: a perfect, steady 10 MHz "station" that sat on top of the real one whenever the band faded. A reference, a divided clock, a network clock or a switching supply can all do this, and 2.5, 5 and 15 MHz are no safer than 10. Please treat the choice of oscillator frequency, receive offsets and every other clock on the board as one decision, and send the frequency plan with the design.

## Connections

- HF antenna: 50 ohm coax from an outdoor wire or a separately powered active loop. It will see nearby lightning, though not direct strikes. Broadcast stations arrive at up to -10 dBm, some only 100 kHz from 10 MHz.
- GPS antenna: active, on 10 m of coax, powered from the board. Someone will short it eventually.
- Ethernet, 100 Mbit/s, to the house router.
- microSD, to hold a week of data when the network is down. After on-board filtering we keep roughly 10 complex samples per second per channel, so files are small.
- Power: a 12 V, 1.5 A plug-in adapter, usually a cheap and noisy one.
- A USB port for set-up, and status lights for power, GPS lock and data being written.

## The oscillator

I assume an oven-controlled crystal steered by GPS. Those can draw several watts while warming up and much less afterwards, and they dislike draughts and warm neighbours. The shed swings from 0 to 40 °C, sometimes 10 degrees in an hour with the sun on the roof. If GPS drops out, keep recording, mark the data, and stay within 10 mHz at 10 MHz for an hour.

## Practical matters

It goes in a die-cast metal box, with the two antenna connectors on one end and everything else on the other. Internal screening cans are welcome. Four layers, please. We will build about thirty, so parts should be ones an assembly house can buy; I don't mind soldering the oscillator by hand.

Receiver architecture, converters, processor and the steering method are all yours. The daily uploads and the analysis are software, and we will write those.
