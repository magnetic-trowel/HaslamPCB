# Six-channel gate drive board for a 600 V SiC motor inverter

For a Formula Student car with hub motors.

**Power side**
- Three half-bridges on a DC link of up to 600 V.
- Six discrete 1200 V SiC MOSFETs in TO-247-4, 32 milliohm class (C3M0032120K or similar), gate at +15/-4 V, about 120 nC each. We may later parallel two per position, so size the drive for that.
- 40 kHz switching, with switch nodes moving at up to 80 V/ns.
- Phase conductors carry 60 A peak and can pass through openings in this board.

**Control side**
- One locking connector, about 100 mm of cable: six PWM inputs, enable, fault, reset, three phase currents, DC link voltage. PWM and analog signals differential; logic is 3.3 V, analog scaling yours.
- Supply 10 to 16 V from the car's low-voltage battery, 6 W at most.

**It has to**
- Detect a shorted switch and have it off within 1.5 µs of the current rising. We assume the MOSFET dies at about 3 µs. Turn-off under fault must not overshoot the 1200 V rating. No false trips: last year's drivers tripped on their own edges and cost us an endurance run.
- On any fault, turn off all six and stay latched until reset.
- Never turn on both switches of a leg, whatever the control board sends.
- Hold every gate off if the supply, the cable or the control board is missing.
- Measure phase current to ±100 A, 1 % after calibration, 100 kHz bandwidth, usable while the neighbouring switch node is moving.

**Rules we are inspected against**
High-voltage and low-voltage areas separate and marked, 12.7 mm apart over the surface, 9.5 mm through a slot, or 4 mm under conformal coating. Solder mask does not count, and chips get no exemption. We can coat. The barrier must pass 1800 V RMS for one minute.

**Mechanical**
The MOSFETs stand in two rows of three on a cold plate. Gate and Kelvin-source leads bend up into this board; drain and power source go to busbars, with a sense tab from each brought up here. Target is 130 x 100 mm, 20 mm height above the board, 70 °C air, strong vibration.

Drivers, isolated supplies, fault sensing method and current sensors are open. DC link capacitors and discharge are elsewhere.
