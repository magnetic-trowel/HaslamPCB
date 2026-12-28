# 230 V sensorless fan drive, replacement for cooker-hood and workshop extractor boards

Requirements note, first issue.

## Why we want it

Repair shops send us extractor units with good motors and dead electronics. The motors are ordinary three-phase brushless types with 310 V windings and three wires, no Hall sensors. We want one board for the common sizes, up to 250 W into the motor, that a competent repairer can wire in under half an hour.

Two uses set the limits. A cooker hood runs an hour a day, sits idle for the rest, and is judged by ear from a metre away. A workshop extractor runs ten hours a day in dust and heat, and nobody hears it, but it must last. Design life is 20,000 running hours.

## Connections

- **Mains:** L, N, PE. 230 V nominal, 195 to 265 V, 50 Hz. Full power from 210 V upward. Below that, giving up some speed is fine and stopping is not.
- **Motor:** U, V, W and frame earth, up to 1 m of unshielded cable. At full load, around 180 V rms between lines and 0.9 A per phase; up to 2.5 A peak while starting. Electrical frequency reaches 250 Hz.
- **Speed, analog:** 0-10 V, input impedance 50 kohm or more. Below 1 V means stop. Also provide a 10 V, 10 mA output so a plain potentiometer can be used. A miswired 24 V on either terminal must do no damage.
- **Speed, digital:** Modbus RTU on two-wire RS-485, 19,200 baud, up to 50 m of cable and 16 units on a line. Motor data (pole pairs, resistance, inductance, current limit, minimum and maximum speed) are also written this way.
- **Fault:** a volt-free contact, 24 V 1 A, closed when healthy.

The speed and fault terminals are touched by people and wired to other equipment. They need reinforced insulation from mains to household-appliance rules. Assume a greasy, dusty surface (pollution degree 3) unless you can show the board is protected from it.

## Running behaviour

Speed range is at least 10:1, up to 3,000 rpm on a four-pole-pair motor. It must start against back-draught that is turning the impeller slowly the wrong way, and catch a fan that is still coasting after a short mains dip. Braking hard from speed pushes energy back into the supply bus, so coasting down is fine.

A blocked impeller, a lost motor phase or a shorted motor lead must end in a safe stop and an opened fault contact. Protection against a shorted lead can't rely on firmware.

Noise is the selling point. Three things cause it: torque steps from the commutation, switching in the audible range, and 100 Hz ripple on the rectified bus appearing as hum. The bus capacitor is the largest part, and usually the one that has died. A conventional choice for this power is a little over 200 µF. We'd like to go well below that, let the bus sag between mains peaks, and have the control compensate for it. That only works if the bus voltage is measured quickly and cleanly beside an inverter that is switching at the same time. At 230 V and full load we don't want to hear or measure a 100 Hz component above 5 % of torque.

## Heat and enclosure

Air inside the hood reaches 65 °C. Reference designs in this class manage about 200 W at that temperature with no heatsink, so 250 W will need some help. The earthed steel floor of our box may be used as a heatsink through suitable insulation. If the electrolytic capacitors run hot, the 20,000 hours are gone. When too hot, slow down first and trip second.

Space is 140 x 85 mm and 40 mm above the board. Mains and motor terminals go along one long edge, and control terminals along the opposite one. Repairers use screwdrivers, so pluggable or cage-clamp terminals please. Someone will probe it on a bench. The bus must fall below 60 V within a minute of unplugging, and an indicator should show while it is above that.

## Mains side

The finished unit has to meet the household limits for conducted emissions (EN 55014-1) and immunity (EN 55014-2: 1 kV surge between lines, 2 kV line to earth, plus fast transients). The motor frame is earthed and its cable has capacitance to it, so every inverter edge sends a pulse of current round through the earth wire. Earth leakage must stay under 3.5 mA at 253 V, which limits how much capacitance the filter can use against that. Inrush must not trip a 6 A type B breaker when four units are switched on together. Idle consumption with the motor stopped and Modbus listening: under 1 W.

## Open

Integrated power module or discrete switches, current-sensing arrangement, controller (any mainstream motor-control microcontroller, and which side of the barrier it sits on), auxiliary supply topology, switching frequency, isolation parts. We'd prefer two layers with everything assembled from one side plus through-hole parts.

Out of scope: power-factor correction, 115 V, Wi-Fi.
