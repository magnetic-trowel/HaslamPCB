# Forty-channel parallel readout for an InGaAs photodiode array

## Purpose

The light in our near-infrared process spectrometer falls on a Hamamatsu G8909-01, a row of forty InGaAs photodiodes. The current prototype reads them through a multiplexer, which smears fast events and makes every channel wait its turn. This board gives each photodiode its own amplifier, and forty analogue outputs go to a digitiser we already own. The board does no conversion and has no processor.

## The detector and where it sits

This part is not a packaged device that plugs in. It is a bare ceramic carrier, 22 x 2.5 mm and 2 mm high, which we glue down and wire-bond ourselves with aluminium wire. The diodes look out from one long side, parallel to the board, so the carrier must sit at the middle of one board edge with a clear view outwards. Along its rear are forty anode pads, 0.15 mm square on a 0.4 mm pitch, and a cathode pad at each end. We need matching bond pads behind it, in a gold finish that takes aluminium wedge bonds, with room for the bonding tool.

All forty diodes share one cathode, so differential pickup across each diode is not possible. Each is about 1.4 pF at 5 V reverse bias and somewhat more at low bias. We will run it at a reverse voltage we can adjust between 0 and 3 V. The absolute maximum is 6 V, and that limit must hold during power-up, power-down and with one supply missing. A detector costs far more than the board, so we want to check all forty channels before one is bonded on.

## What each channel must do

| Item | Requirement |
|---|---|
| Useful photocurrent | 1 to 40 µA |
| Output scale | 100 mV per µA, 4 V at full scale |
| Bandwidth | DC to 50 kHz, no peaking |
| Noise in the dark, referred to the input | below 0.5 nA RMS over the full bandwidth |
| Channel-to-channel gain | within 1 % without trimming |

The output polarity may be either way as long as all forty agree. Offsets can be a few millivolts, since we subtract a dark reading, but they should not drift by more than 1 mV over an hour in a normal lab.

Neighbouring channels matter to us more than raw noise. The detector has a small optical and electrical crosstalk of its own, and we correct for it. What we cannot correct is a contribution that varies with frequency and with which pair of channels is involved. A full-scale signal on any channel should add less than 0.1 % of its size to any other channel, from DC to 20 kHz.

## Where we expect trouble

Forty amplifiers will not fit beside a 16 mm row of pads. Some inputs will be a few millimetres long and others several centimetres. An earlier attempt used a very fast amplifier, and the long channels oscillated while the short ones behaved. We don't need that speed. We do need every channel to be stable and to have the same bandwidth within about 5 %, regardless of where its amplifier ended up.

The amplifier outputs swing volts while the inputs carry microamps. At 20 kHz, even a tenth of a picofarad from one channel's output to another's input uses up the crosstalk allowance. The forty outputs also have to leave the board somehow, past those inputs.

The shared cathode is the other common path. With every diode lit it carries up to 1.6 mA, and any movement of that node reaches all forty channels at once.

## Outputs and power

The digitiser has 1 MΩ inputs, ±5 V range. We connect through two 50-way, 1.27 mm ribbon cables with ordinary 2.54 mm IDC sockets, 1 m long, twenty channels on each, and every signal needs its own ground conductor beside it. The amplifiers must stay stable into the cable and survive an output shorted to ground. Keep channel order simple along the connectors, because a scrambled map has cost us days before.

Power is a linear bench supply, ±12 V, on a three-way locking connector, and we would like to stay under 250 mA per rail. Reversed leads must not destroy the board. One LED per rail is enough, provided its light cannot reach the detector.

## Mechanics

The board goes in a metal box, 160 x 100 mm inside, with the detector in the middle of one long side facing the optics and the cables leaving opposite. The optics mount overhangs the first 20 mm behind the detector edge, so parts on the detector side of the board there must stay under 3 mm. Components on both sides are acceptable, with 6 mm of clearance underneath. Leave room for four M3 mounting holes.

The amplifier type, how channels are grouped, the layer count and the method for testing channels without a detector are yours to choose.
