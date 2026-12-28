# Impedance sweep board for sorting used lithium cells

- **Cell:** one lithium cell, 2.0 to 4.3 V, from an 18650 to a 100 Ah prismatic. Four wires to a clamp fixture about 0.5 m away: one pair carries current, the other senses voltage.
- **Stimulus:** sine current up to 1 A peak, 0.1 Hz to 5 kHz, no net charge or discharge.
- **Range:** 0.3 to 100 mΩ, magnitude and phase.
- **Temperature:** one 10 k thermistor taped to the cell.
- **Host:** USB to a bench PC, which stores and plots. The board does the sweep and returns complex impedance.
- **Supply:** 12 V, 2 A wall adapter.

We grade second-life cells. Our 1 kHz meters give one resistance figure, and tired cells pass. The difference shows between about 1 and 10 Hz, so we need the whole curve, at five points per decade, in under two minutes.

Accuracy wanted: 1 % of reading plus 5 µΩ up to 100 Hz, relaxing to 5 % plus 5 µΩ at 5 kHz. The voltage across the cell should stay near 10 mV peak or below so that the cell behaves linearly; the board should reduce the current for high-impedance cells by itself.

Two things make this hard. At the bottom of the range the signal is 300 µV sitting on 4 V. That DC has to be dealt with, and it drifts during the sweep, yet at 0.1 Hz whatever removes it must not shift the phase we came to measure.

The other is magnetic. Any coupling from the current pair into the sense pair reads as inductance in the cell: 10 nH is 0.31 mΩ at 5 kHz, as large as our best cells. We will subtract a run on a shorting bar, but that only works if the coupling is small and never changes. Aim for under 1 nH from the board and its fixture connector together.

Operators will clip cells on backwards and pull them off mid-sweep. Neither may damage the board or the cell, and a big cell can deliver over a thousand amps into a fault. A firmware crash must not leave DC flowing.

Current source topology, converters, controller and connector are yours to choose. Charging, capacity testing and packs are out of scope.
