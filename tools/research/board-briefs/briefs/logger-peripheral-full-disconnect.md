# Full-disconnect module for a field logger's card and sensors

Cutting only the supply to the memory card in my cave and reef loggers didn't work: it powered itself back up through its data pins. The loggers sleep at about 3 µA and stay out for years.

**What it does**

Between readings it completely disconnects two groups, both wired to my logger board:

- a microSD card: supply plus four SPI lines, 8 MHz
- a sensor cluster: 20 mA supply, I2C at 400 kHz and two lines that may be analogue

Each group has its own enable from my 3 V processor. Both stay off while its pins float in reset.

**Power**

Two lithium AA cells in series, 3.6 V fresh and 3.0 V near the end, with up to 1 Ω of resistance when cold. The card can pull 200 mA while writing and needs 2.7 V. Turning a group on mustn't dip the battery by more than 100 mV, even with 47 µF on the far side.

**What matters**

With both groups off and my signals sitting high or low, the module adds under 100 nA in total at 25 °C. A switched-off supply falls below 0.1 V within 100 ms, so everything wakes properly reset.

**Fit**

It solders flat onto my board by its edges, parts on top only, 25 x 20 mm at most to suit a narrow tube.

Switch choice is yours.
