# Freeze-alarm tag for vaccine carriers

Vaccine that has frozen against an ice pack looks normal and no longer works. This tag rides among the vials. A clinic worker glances at it: tick means good, cross means the contents spent 60 unbroken minutes below -0.5 °C. Users can never clear it.

Accuracy is ±0.5 °C at 0 °C, and ±5 minutes on the hour. The tag must work from -20 to +43 °C and run three years from one non-replaceable CR2032. Allow for a cold, aged cell: average draw should stay under 3 µA, display included, and short current peaks matter as much as the average.

The display is a small bare segment glass, always on. A supervisor reads the log through bare contact pads with a 3.3 V serial pogo fixture: the last 60 days at ten-minute intervals, plus every freeze event. The log must read with the cell dead.

It is matchbook sized, about 50 x 38 mm and 6 mm thick in its case. At that size the cell, the glass and a warm thumb all sit near the sensor, but it has to report the vials.

Every trip from cold box to humid clinic wets it. A water film of a few megohms across the sensor can shift the reading half a degree, and wet read-out pads must neither drain the cell nor corrupt the log.

No radio. Thousands will be made, so cost matters.
