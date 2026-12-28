# Coin-sized bias supply for a pocket scintillator

The bias supply for the silicon photomultiplier in our pocket gamma detector is eating the battery. The usual chip took over 4 mA from our 3.3 V rail. We want under 0.7 mA average with the detector seeing only background.

The output is set per unit at the factory, anywhere from 28 to 42 V, because we buy detectors from two makers. Load is about 5 µA at background and up to 50 µA near a hot source; it may use more battery then.

Gain follows the voltage above breakdown, and breakdown climbs about 26 mV per °C on one detector and up to 35 on the other. The bias should follow by itself, within 100 mV of ideal from -10 to 40 °C at any load, slope chosen at build. The temperature that counts is the crystal's, 20 mm away on short wires, not the board's.

Bursting a converter to save power is fine by us, but the pulse amplifier sits 5 mm above this board, and a burst that looks like a light flash is a false count. Ripple and noise together must stay under 10 mV.

A round board, 20 mm across, parts on one side, under 3 mm tall. One logic enable; off means under 5 µA. The processor can't lend a clock or DAC.
