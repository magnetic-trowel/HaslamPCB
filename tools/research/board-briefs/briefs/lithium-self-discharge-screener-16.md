# Overnight self-discharge screener for sixteen lithium cells

One cell with a soft internal short can spoil a whole battery pack, and we have no quick way to find it. Our school electric-vehicle club builds packs every autumn from a few hundred 18650 and 21700 cells, some new, some donated. Capacity and resistance we can already measure. The bad cell passes both, goes into a parallel group and slowly drags that group down over the winter. Today we write the voltage on each cell with a marker and measure again a month later.

I'd like a sixteen-channel board that does it overnight. Each rested cell is held at exactly its own open-circuit voltage by a tiny source. After things settle, the current needed to keep it there is the cell's self-discharge current. A good cell at half charge needs somewhere between 3 and 20 µA. One I want to throw out needs 50 µA or more, and the worst are at several hundred.

## What it must achieve

- Cell voltages from 2.8 to 4.25 V, each channel with its own set point. A batch is usually within 30 mV.
- Readout from 1 to 500 µA. Most important is comparing cells in the same batch: channels should agree within 5 µA below 100 µA, and within 5 % above that. The absolute figure can be looser.
- A result I can trust within 12 hours of pressing start, from cells that have already rested for two days.
- The source has to match the cell to about 10 µV before it connects.
- A log of all channels about once a minute, with the cell temperatures.

## Why this is awkward

Around half charge a 3 Ah cell behaves like roughly ten thousand farads behind a few tens of milliohms. If the total resistance between source and cell is one ohm, a single microvolt of drift in the source pushes about a microamp, and settling has a time constant of around three hours. Less resistance settles faster and makes drift worse; more does the opposite. That compromise is yours to make, and I'd like to see the reasoning.

The drift has to be judged against a four-volt set point, not against zero, and our workroom moves about 3 °C between evening and morning. An ordinary good reference moves by several microvolts per degree at that level. If you can arrange for whatever drift is left to be the same on all channels, or to be measured and subtracted, that is as good to me as removing it.

The cells drift too: some move by 100 µV per degree or so. They sit together in a foam-lined box beside the board, and I need each cell's temperature resolved to 0.01 °C. Matching between sensors matters less, because I look at change over the night.

Finally, anything on the cell side of the current measurement that leaks, such as a clamp, a switch or a dirty board surface, looks exactly like a bad cell. Dissimilar metals near a warm part produce microvolts as well.

## Connections

Each cell has its own cable, about half a metre long, with separate force and sense pairs and a two-wire thermistor. I will wire the holders. Use locking connectors that a fifteen-year-old can plug in a hundred times, arranged in channel order. A two-colour LED per channel, next to its connector, should show settling, pass or reject.

Power is a 12 V, 2 A plug-in supply of no particular quality. The whole board should use less than 5 W, since its own heat is part of the problem. USB-C goes to a laptop for setup and live data. The laptop will be plugged in, unplugged and moved during a run, and that must not disturb the readings. The board also has to finish and store a run with no computer attached; a microSD card is fine.

## Students

Someone will insert a cell backwards. These cells can deliver tens of amps into a fault, so a reversed cell, or two leads touching, must not burn a track or upset the neighbouring channels. A channel should never be able to push or pull more than a few milliamps, whatever the firmware does. If the mains fails at 3 a.m. the cells must be left essentially unloaded, below 1 µA each, until someone arrives. Resuming the run afterwards would be nice but isn't needed.

## Left to you

You choose the controller, converters, reference scheme, and whether to use sixteen complete channels or share the expensive parts. Sharing is fine only if every cell stays held continuously; disturbing one starts its wait again. I'd also like a way to check a channel without a cell in it, so we can tell a bad board from a bad cell.

It does not need to charge, cycle or measure capacity. The board will lie flat in a ventilated plastic case; size is not critical, though something near A4 or smaller suits our shelf. Four layers is acceptable.
