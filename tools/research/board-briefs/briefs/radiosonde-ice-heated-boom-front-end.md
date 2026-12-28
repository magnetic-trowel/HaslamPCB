# Temperature and humidity front end for a reusable radiosonde

Interfaces first, since the rest of the sonde already exists.

| Side | What is there |
|---|---|
| Sensor boom | Flexible printed tail, about 120 mm, 0.5 mm pitch contacts, plugged in by hand; we print it to your contact list |
| On the boom | Bare platinum wire, 1000 ohm at 0 °C, for air temperature; a humidity chip carrying a capacitor, a second 1000 ohm platinum sensor and a heater |
| Tracker | 3.3 V serial at 9600 baud, one record per second, plus a line that says "transmitting" |
| Power | Two AA lithium cells in series, shared with the tracker: 3.6 V fresh, 2.2 V when cold and nearly spent |

We are a weather research group. We fly these under balloons to about 30 km and recover them when we can. The point is to see thin humid layers, and layers colder than saturation over ice, that a consumer humidity chip smears out. The air goes from +40 to -80 °C and from 1000 to 10 hPa. The board sits in foam beside the batteries and swings from about +40 to -30 °C in a flight of up to three hours.

What has to be measured, once per second each:

- Air temperature to 0.02 °C resolution, 0.2 °C accuracy after our chamber calibration.
- Humidity capacitance, 150 to 200 pF, moving 0.2 to 0.3 pF per percent relative humidity. We want 0.2 % resolution, so about 50 fF, and 1 % stability over the flight from the electronics alone.
- Humidity chip temperature, to 0.1 °C, because it is heated and the reading means nothing without it.

Whatever you compare the sensors against rides through the same 70 °C swing, and 1 % is only 0.2 to 0.3 pF.

The heater is about 40 ohm. In flight it holds the chip some 5 °C above the air so that ice does not form, using up to 200 mW, and that full power must still be available when the pack is at 2.2 V. Before launch, at the same full power in still air, it bakes the chip to somewhere above 100 °C to give us a zero-humidity point. A crashed processor must not leave it on. Apart from the heater we can spare 15 mA average from the pack.

Three things have hurt us before. Moving the boom, or wetting it, changed the reading, since the tail has capacitance of its own and a film of water at the connector leaks. The heater current returned through the tail next to the sensor lines and showed up as false temperature. And the tracker's transmitter, 100 mW near 403 MHz with its antenna centimetres away, uses that same tail as a receiving antenna; readings stepped each time it keyed. Dropping samples during transmission is not a solution, because some trackers transmit continuously. Also, the bare wire heats itself in thin air, so a generous measuring current that looks fine on the bench will be wrong at 10 hPa.

Outline 60 x 35 mm at most, with the boom connector alone on one short end, and under 12 g without batteries. We will coat the board. The measuring method, the processor and the heater drive are open. Radio, GPS and pressure stay on the tracker, and the solar radiation correction is done on the ground.
