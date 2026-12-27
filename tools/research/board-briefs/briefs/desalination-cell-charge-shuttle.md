# Charge shuttle for two capacitive desalination stacks

Our pilot plant cleans brackish well water with two carbon-electrode stacks working in opposition. One adsorbs salt while charging; the other releases it discharging. Every ten minutes they swap. Today the discharge energy heats a resistor.

Each stack behaves like an enormous leaky capacitor, 0 to 1.2 V, never reversed. Both need regulated current, either direction, settable to 60 A and accurate to 1 %, including close to zero volts. The plant's 12 V solar battery bus (10.5 to 14.8 V) makes up the losses. Whether charge travels through that bus or directly between stacks is your decision.

Discharging at 60 A from 1.2 to 0.2 V, I want 75 % of the energy arriving at the board's stack terminals recovered, measured at the bus, or at the other stack if you go direct. Sixty amps through 5 milliohms wastes 18 W, and the discharging stack averages only 42 W.

Above 1.2 V the water starts to split and the electrodes corrode. An independent circuit must stop charging by 1.25 V, measured through separate sense leads, even if one falls off. A charged stack will feed hundreds of amps into any switch that fails or sticks on, and the battery may disconnect while energy is coming back.

Stacks connect by bolted lugs on half-metre cables. Setpoints and logging run over isolated RS-485. The enclosure is shaded, dusty and reaches 45 °C. No fan.
