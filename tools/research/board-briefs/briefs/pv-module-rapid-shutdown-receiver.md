# Rapid-shutdown receiver, one PV module

**Function.** Sits behind a rooftop module, in series with its output. Closed only while the SunSpec rapid-shutdown "permission to operate" code is present on the DC wires. Signal lost: open within 13 s. Signal back: close within 20 s, unattended.

**Module.** Up to 60 V open circuit, 15 A continuous. 6 to 30 units in series, string up to 1000 V to earth. Two leads in, two out.

**Signal.** S-FSK, 131.25 and 143.75 kHz, 5.12 ms per bit. Permission is the word 00011101101 (1 = 131.25 kHz) sent three times, then about 0.9 s of silence. Decode 1.2 to 142 mA rms, on top of the DC and inverter ripple. Noise must never pass for permission.

**Impedance at the string leads.** 1 to 8 ohm at the two tones, under 6 ohm from 20 to 100 kHz. Holds with the switch open or closed: other units listen through this one.

**When open.** Output 0.6-1 V, at least 10 mA. Neighbours may still push 15 A through the string; it needs a path past the module, for hours if a unit has failed.

**Power.** From its own module only. Must wake at dawn, stay awake while shut down.

**Environment.** -40 to 85 °C under the module, potted, no airflow, nearby lightning. 25-year life, no maintenance.

**Faults.** Any firmware hang ends open.

**Open.** Receiver architecture, processor, switch, coupling method, board size. Certification is separate.
