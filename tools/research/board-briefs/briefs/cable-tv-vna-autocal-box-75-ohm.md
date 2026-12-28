# 75 ohm automatic calibration box for a two-port network analyser

Screw-on F calibration standards wear out quickly when the analyser is recalibrated four or five times a day, as ours is for cable-TV amplifier repair. The electronic calibrators we can afford are all 50 ohm.

- Two F female ports, 75 ohm, 5 MHz to 1.8 GHz, up to +10 dBm from the analyser
- On command, each port sees an open, a short or a load, or the two are joined as a thru
- USB-C for power and control, 5 V at 500 mA maximum, warm-up included; it should appear as a serial port
- Room for the box's own measured S-parameters, a few hundred kilobytes, readable over USB

The standards needn't be ideal, because we'll characterise each box once on a reference analyser. They must repeat, leaving aside the F joint itself: within 0.03 dB and 0.3 degrees at 1.8 GHz for six months, in a workshop that swings from 12 to 32 °C. So I want the switches and standards held at one temperature above ambient, ready within ten minutes of plugging in, with a "stable" flag the software can read. Every signal line, ground and connector carries heat away from the warm part while still having to look like 75 ohm.

Heater switching must not show up in a measurement. F connectors get wrenched, so that force shouldn't reach the parts that matter.
