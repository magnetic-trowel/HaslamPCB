# Turtle tag that grabs a satellite snapshot between dives

We fit tags to nesting loggerheads under permit and get some of them back when the same females return to the beach, weeks later or some seasons on, perhaps with a flat cell. A normal GPS tag needs many seconds of clear sky. Our turtles give us one to three.

## The idea

The tag doesn't work out a position. When it surfaces it records 12 ms of raw L1 signal, 1 bit per sample at about 4.092 MHz, and goes back to sleep. That is roughly 6 KB. We solve the position later on a laptop, with software we already have. A median error of 10 to 12 m, as published receivers of this kind get, is fine.

It must hold at least 10,000 snapshots, each with time, temperature and battery voltage. We'll set a minimum gap between them, typically 50 minutes, so about a year.

## The race at the surface

Two electrodes in the outer face sense sea water. From the moment they clear, I'd like the snapshot finished within 200 ms, including whatever time the oscillator and radio need to settle. Two things to know:

- A wet shell keeps a film of water across the electrodes, so "out" looks a lot like "in". The threshold needs to be adjustable in firmware.
- A steady voltage on metal in sea water will eat it within weeks.

The bit stream can't lose a sample. One slip shifts everything after it by about 73 m. Frequency matters too: 0.5 ppm on the reference is already 800 Hz at L1, and nothing may pull it during the capture. The clock that keeps the date should stay within about 10 ppm.

## Power

One year from a cell sealed inside, chosen by you. Water runs from 10 to 30 °C. An existing design of this type sleeps at 1 to 2 µA, peaks at 25 mA and uses under 0.3 µAh per snapshot. Sleeping and watching the electrodes will dominate; I'd aim for 5 µA average for the two together. Bear in mind that small long-life cells dislike sudden pulses after months of rest.

## The block

Board, antenna and cell are potted solid in epoxy, no larger than 45 x 25 x 15 mm outside and under 35 g. It goes to 150 m, so no air pockets.

The antenna has to be on or in the board, facing up. Epoxy will pull its tuning down, the cell sits right beside it and there is a wet shell underneath. A small L1 antenna has only a few megahertz to spare, so tuning it in air is no use. We need a way to retune it after measuring potted samples, and a way to connect a cable for that before potting.

Once potted, nothing opens. We still have to set the clock, arm the tag, download 60-odd megabytes in under 15 minutes and, if you chose a rechargeable cell, charge it. How is up to you. Any exposed contacts mustn't corrode or drain the cell in salt water.

## Practical

The radio chip in the published design seems to be out of stock everywhere. Any L1 front end that gives raw samples will do, if we can buy enough for 50 tags. Microcontroller and memory are your choice, and we can adapt firmware in C.

No live tracking, no depth sensor. Four layers is fine.


