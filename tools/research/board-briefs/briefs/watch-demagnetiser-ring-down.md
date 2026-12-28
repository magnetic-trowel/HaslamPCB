# Desktop watch demagnetiser with a before-and-after reading

A mechanical watch that suddenly gains minutes a day is usually magnetised. I see plenty at my repair bench, and the cheap blue boxes only work if you draw the watch away at the right speed with the button held. I want a unit where the customer's watch sits still, I press one button, and it tells me whether it worked.

The coil is already wound: 55 mm bore, 30 mm tall, 1 mH, 0.3 ohm, about 2.3 mT per amp at the centre. It sits over the board, with the watch inside it. A charged capacitor should ring through it and die away naturally. I need 40 mT at the first peak, so roughly 17 A, at somewhere between 300 and 600 Hz so the field gets through a steel case.

The dying away is the whole job. Each half cycle should be at least 75 % of the one before, both polarities alike, with no step or clipped half cycle until the field is below 50 µT. The one I built from a magazine circuit stopped ringing abruptly near the end, and watches came out magnetised again.

A magnetometer on the board under the watch takes a reading before and after. The leftover field from a hairspring is tiny, so I need to see a change of 0.5 µT on top of the earth's 50 µT. The same sensor sits through a pulse of tens of millitesla and must come back with its zero intact. Anything magnetic near it, on the board or holding it down, will get magnetised as well and spoil the reading.

It runs from a USB-C charger, 5 V and no more than 500 mA, ready again within 10 seconds. Charge only after the button is pressed, never while idle. If the plug is pulled mid-charge, the capacitor should be below 5 V within 10 seconds.

Three lights will do: ready, done, still magnetised. It should also flag a pulse that didn't come up to strength.

Capacitor value and voltage are up to you; I'd be happier with a lower voltage if it gets there. The board can be 100 x 100 mm at most, with button, lights and USB along the front.
