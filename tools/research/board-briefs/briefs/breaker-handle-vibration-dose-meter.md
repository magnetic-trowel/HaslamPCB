# Personal vibration dose meter that clips to a breaker handle

Interfaces and limits first, background after.

**Sensing:** three-axis acceleration at the tool handle. Frequency range 6 to 1,250 Hz, which is what the ISO 5349-1 hand-arm weighting covers. Peaks to 150 g on each axis without clipping.
**Accuracy:** weighted total within 10 % from 2 to 30 m/s², after calibration on a shaker table.
**Display:** green, amber and red, legible in full sun and through dust, plus a buzzer for each change of colour.
**Input:** one button, usable in thick gloves.
**Data and charging:** one USB-C port for both. Bluetooth Low Energy to the supervisor's phone would be welcome if it doesn't cost us the battery life.
**Battery:** rechargeable; five 10-hour shifts between charges, with up to 3 hours a day of actual tool running.
**Environment:** -10 to 45 °C, rain, concrete slurry, dropped daily.

We equip demolition and roadworks contractors. The law here sets a daily action value of 2.5 m/s² and a limit of 5 m/s², both averaged to an eight-hour day. Our customers work from tables and a stopwatch. That goes badly: at a typical 14 m/s² for a breaker, a man reaches the action value in 15 minutes and the limit in about an hour, and nobody remembers the true trigger time at the end of a shift.

Each worker gets his own unit. A steel clamp stays on every tool; the unit slides into it and locks, so the dose follows the person. We looked at wristbands and rejected them, since a sensor on the hand reads well below one on the handle and the error depends on grip. Amber is the action value and red is the limit. The unit must notice for itself when the tool is actually running, and must not count being carried, set down or thrown in the van.

For every minute of running it should store the weighted value per axis and also the unweighted level in octave bands, because the weighting is disputed at high frequency and we may have to recalculate later. Keep 30 days. A flat battery must not lose the day's total.

The hard part is the hammering. Each steel-on-steel blow is a spike with energy far above 1,250 Hz, while the weighting puts most emphasis on 8 to 16 Hz. If a spike overloads the sensor or anything after it, or folds down from above the sampling rate, it reappears as low-frequency vibration that never existed and the worker is sent home early. Where an overload does happen, the reading must be marked suspect, not quietly used. A board that flexes or a cell that rattles near the sensor does the same damage, so the sensor has to move exactly as the clamp does. We need the board's own resonances well above the measuring range.

The housing is a cast aluminium block about 60 x 40 x 22 mm outside, with the clamp rail along one long side and the USB port, under a rubber plug, on the short end away from the chisel. Allow 3 mm for walls. Total weight under 120 g, or it starts changing what it measures.

The same shaking works on our own hardware for years: battery leads, connectors, crystals, anything tall. Sensor technology, processor, cell and display type are yours to choose, but nothing should need hand calibration beyond the shaker run. This is a management aid, not a certified legal instrument.
