# Two-sensor flame detector board for a paint spray booth

Connections, on one edge, screw terminals for the field wiring:

- 24 V DC from the alarm panel, 18 to 30 V, 100 mA maximum besides the test outputs
- Alarm relay, normally open, 30 V 1 A, with terminal room for the panel's end-of-line resistor
- Fault relay, held in while healthy, so a dead board reads as a fault
- Two switched 24 V outputs, 100 mA each, for test emitters I mount outside the windows
- A service port streaming both sensor channels to a laptop

This is for a furniture shop. The detector looks into the booth from a sealed metal housing outside the hazardous zone. It stops the spray pumps and warns people; the certified fire system stays.

Two sensors must agree. One is a gas-discharge UV tube, Hamamatsu R2868 or equivalent. It wants 325 V DC, within 25 V, at under a milliamp, and must be extinguished for at least 2 ms after each discharge. Its output is a count: under 10 a minute in the dark, up to tens a second facing a flame. The other is a pyroelectric detector with a 4.3 to 4.4 micron filter and a built-in buffer, watching for the 1 to 20 Hz flicker of hot carbon dioxide.

A 100 mm dish of burning solvent at 4 m must alarm within 3 seconds. Welding next door excites the UV tube, and warm machinery moves the infrared channel; neither alone may close the alarm relay. Firmware decides, so it needs the flicker waveform and pulse count.

Each tube discharge is an abrupt collapse of nearly a hundred volts, and the infrared signal next to it can be well under a millivolt; a UV burst must not look like flicker. The high-voltage supply is also so weak that damp overspray dust across it can drop the tube voltage and silently blind the detector; report that as a fault.

Both sensors mount on the board, facing the same way on 40 mm centres. The board must fit 100 x 80 mm. The exhaust fan shakes the housing, and pyroelectric elements are microphonic. Ambient is 0 to 50 °C. Technicians open this live: mark the high voltage and bleed it within seconds.
