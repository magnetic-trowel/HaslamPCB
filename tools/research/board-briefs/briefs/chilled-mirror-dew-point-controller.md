# Chilled-mirror dew point controller for a museum store

The eleven humidity loggers in our small museum's collections store never agree, so I want one instrument I can trust. A volunteer has built the sensing head; we need the electronics to run it.

The head is a polished metal mirror on a small Peltier, with a finned heatsink and a 12 V, 100 mA fan with a tacho wire on the hot side. A 20 mA infrared LED lights the mirror. One photodiode sees the direct reflection, a second sees only light scattered by droplets. A four-wire PT100 is buried in the mirror and another sits in the incoming air. The heatsink has a thermistor. Everything arrives on one 40 cm cable.

The controller cools the mirror until dew just forms and holds that film steady; the mirror temperature is then the dew point. I need it right to 0.2 °C from -10 to +20 °C, in rooms at 15 to 25 °C. The head will use up most of that allowance, so keep the electronics to 0.05 °C, with the reading steady to 0.005 °C.

The Peltier takes up to 3 A at roughly 4 V, in either direction. We need to heat as well as cool: once a day the mirror is warmed to drive off the film and re-zero the optics, and below freezing we must melt and re-form it to know whether we have water or frost, which differ by about a degree at -10 °C.

A clean mirror gives about 20 µA from the direct photodiode, and the loop works on a drop of a few percent, so changes of 20 nA matter. Those wires and the PT100 leads share a cable and a small board with the Peltier current. Our breadboard used raw PWM and the film "breathed" with it. The store's lights flicker at 100 Hz and must not register either.

Power is a 12 V, 2 A plug-in adapter. I'd like USB-C to a laptop for logging, plus a header for a small I2C display and two buttons. If the fan stops, the heatsink overheats or the head is unplugged, the Peltier must shut off even if the software has hung.

Analogue or digital control is your choice.
