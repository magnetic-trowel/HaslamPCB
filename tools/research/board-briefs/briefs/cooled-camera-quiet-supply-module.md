# Quiet four-rail supply module for a cooled astronomy camera

The sensor in my deep-sky camera has to be held at -10 °C, and a few centimetres away its supplies burn over 20 W, because everything is linear from 12 V. Switchers would fix the heat, but my first attempt left faint bands across every long exposure. I need a small supply module that mounts on my sensor board.

**Rails**

| Rail | Full load | Feeds |
|---|---|---|
| 3.3 V | 0.5 A | FPGA I/O, USB |
| 2.9 V | 0.4 A | sensor analog |
| 1.8 V | 0.6 A | sensor I/O, memory |
| 1.2 V | 0.8 A | sensor and FPGA core |

That is just under 5 W. Total loss should stay below 1.5 W. The sensor needs 1.2 V, then 1.8 V, then 2.9 V, and the reverse going down, including when somebody pulls the plug.

**Quiet**

No switching line above 20 µV RMS on any rail up to 30 MHz, measured at the pins where the module meets my board. On 2.9 V I'd also like total noise under 10 µV RMS from 10 Hz to 100 kHz. During a ten-minute exposure the load falls to about a tenth, and the ripple must not change character or wander in frequency then: that is exactly when I'm collecting light. An input to lock the switching to my 1 MHz, 3.3 V camera clock would help.

My failed version had a filter that looked excellent in simulation and did little on the board. I'd rather not have a metal can; if you're sure one is needed, leave room for it.

**Input**

12 V nominal at the end of 3 m of thin cable shared with a dew heater and mount motors, so 9.5 to 14.5 V, moving by half a volt whenever the heater switches. The camera's own cooler, 3 A and pulsed, hangs on the same feed.

**Fit**

40 x 30 mm at most, 8 mm tall, sitting in still, dry air that can reach 40 °C. My board can take heat through the pins. Castellated edges or pin headers, your choice. It needs enable and power-good. Converters, filters and any regulators after them are up to you.
