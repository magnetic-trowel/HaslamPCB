# Fine sun sensor head, 20 mm square

This board sits behind an aperture on a CubeSat face and reports where the sun is, in two axes: 0.1° within 30° of boresight after calibration, 0.5° out to 55°.

The detector is a Hamamatsu S5980 quadrant photodiode; we supply it. Our filtered 2.5 mm window rides 0.7 mm above its light-sensitive surface, so nothing else on that side may stand taller than the diode. In full sun each quadrant gives about 40 µA head-on, and from 3 to 60 µA across the field.

Near boresight, 0.1° moves the ratio by one part in a thousand of the total, roughly 160 nA. The board runs from -40 to +80 °C, and this diode's dark current climbs 15 % per degree, so the datasheet's harmless nanoamps can become microamps when hot.

The same 0.1° shifts the light spot by just over a micron. A fixed placement error calibrates out; one that drifts with temperature doesn't. The window plate bolts to the same holes as the board, in a pattern you choose.

Supply is 3.3 V ±5 %, 30 mW average. On request over a half-duplex RS-485 pair, 20 times a second, send all four quadrants sampled together, plus board temperature. We compute the angle and handle Earth's reflected light.

Vacuum rules out wet electrolytics and outgassing plastics. The cable leaves from the back. The rest is yours.
