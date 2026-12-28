# Capacitive fuel sender that drives an old dash gauge

Ethanol fuel eats the resistance track in classic-car tank senders. This replaces the float with a coaxial tube probe, 250 mm long.

The board sits under a sealed cap on the sender flange: 60 x 22 mm at most, up to 85 °C. The outer tube is tank ground. Two bare metal inner electrodes come up through insulators in the flange: the full-length one, about 25 pF dry, and a 20 mm reference section at the bottom that stays submerged. Petrol roughly doubles the dry capacitance. High-ethanol blends multiply it by twenty or so and also conduct, more so with water in them, so a slow capacitance measurement sees a resistor. Level should be right within 5 % of full scale on any blend. Smooth slosh over tens of seconds.

Outside the tank there are three wires: switched 12 V (cranking dips, load dump, the odd reversed battery), chassis, and the gauge wire. The gauge needs a real resistance to chassis, selectable as 240-33, 0-90 or 73-10 ohm, empty to full. Currents reach 200 mA, and some gauges are fed from a vibrating regulator that chops the supply, so a fixed current reads wrong.

No single failure, including 12 V arriving somewhere it shouldn't, may put more than 10 mA or 20 µJ into the probe. A dead probe or dead board should read empty.

Measurement method and calibration are yours.
