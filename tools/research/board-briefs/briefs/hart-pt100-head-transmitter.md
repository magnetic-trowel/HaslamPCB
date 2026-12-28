# Two-wire HART transmitter for a Pt100 connection head

Purpose: a head transmitter our technicians can repair, replacing potted ones. It fits a standard DIN form B head: 44 mm round, 7 mm centre hole for the sensor wires, two M4 fixings on 33 mm centres. Total height under 20 mm.

Input is a Pt100, two-, three- or four-wire, -200 to 850 °C, up to 20 ohm per lead. The digital reading, two-wire lead resistance aside, should be within 0.2 °C at room temperature and 0.5 °C over the electronics' -40 to 85 °C. The current output may add 0.05 % of span, 0.15 % over temperature. An open or shorted sensor must be reported.

Output is a 4-20 mA loop, also the only power. The terminals see 12 to 36 V, either polarity, behind 250 ohm or more. Alarm current is 3.6 or 21 mA; that, range and wiring type are set over HART.

HART runs on the same pair: 1200/2200 Hz tones, about ±0.5 mA on top of the DC. So at low alarm the whole circuit, sensor excitation included, must live on under about 3 mA, without current lumps landing in the HART band. At 36 V and full current the puck dissipates 0.8 W beside its own measurement.

Loop wiring runs near contactors: ±4 kV contact discharge, ±2 kV fast transients.

Our probes are insulated, so no galvanic isolation. Hazardous-area approval is out of scope.
