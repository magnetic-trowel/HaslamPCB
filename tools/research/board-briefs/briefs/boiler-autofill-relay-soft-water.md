# Boiler autofill relay that can see very soft water

On old two-group espresso machines, the part that is nearly always dead, and never available, is the little box that keeps the steam boiler topped up. I want to build my own replacement for the machines I restore, with no microcontroller: ordinary analog and logic parts that any repair shop can follow with a meter and replace in ten years' time. No leadless packages, please.

The sensing side is one stainless steel rod, poked through an insulator in the top of the boiler, on a single wire up to 1.5 m long. The other electrode is the boiler itself, which is bonded to mains earth.

What killed the last two boards I tried is the water. Many cafes now run reverse osmosis, so I have to work down to about 20 µS/cm cold. By my reckoning a clean, properly wetted rod is then 15 to 60 kilohms to the boiler, and a film of scale can take it to 150. Ordinary tap water gives a few hundred ohms to a few kilohms. But the insulator grows a wet, dirty crust in the steam that I have seen fall to around 500 kilohms, and that must still count as dry. I want one trimmer for sensitivity, usable from roughly 20 to 300 kilohms.

The rod must not be plated or eaten away, so the excitation has to be true AC with no net DC through the water, and no more than a volt or two. Steel rod against a copper boiler makes a small battery of its own, a few hundred millivolts, and the reading should ignore it. The wire shares a loom with the pump motor and heating elements, so expect plenty of 50 Hz on it, plus bangs when things switch.

Supply is 230 V mains, 207 to 253 V, 50 Hz. The outputs are:

| Output | Load |
|---|---|
| Fill solenoid valve | 230 V AC, 15 VA holding, a few times that at pull-in |
| Pump | volt-free contact, 230 V motor, 1.5 A running, about 8 A for the first moments; the brew switches also feed this motor |
| Heater permit | volt-free contact in series with a 230 V contactor coil, under 100 mA |

Boiling water sloshes, so the fill should start only after the rod has been dry for a few seconds, and run on a little after it gets wet. If a fill runs past a limit I can set, 30 to 120 seconds, something is broken. Close the valve, stop the pump, light a red lamp and stay that way until the machine is switched off and on. The heater permit is closed in normal running and must open on that fault, or if the box loses its own power, so the elements can't cook dry. I'd also like lamps for power, water seen and filling.

It sits behind a side panel next to the boiler. Assume 70 °C air, damp and greasy. I'll varnish the finished board. It should fit 100 x 80 mm and stand no more than 35 mm tall, with four screw holes, mains wiring on one side and the probe on the opposite side.

The probe signal, the timing and the low-voltage supply are up to you. Remember that the probe circuit is earthed through the boiler whether you like it or not, and that people touch that boiler.
