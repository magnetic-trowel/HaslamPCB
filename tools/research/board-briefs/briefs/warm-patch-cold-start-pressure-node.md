# Pressure sensor node that warms its own processor at -55 °C

The node sits unpowered for days at around -55 °C, then must be reading a pressure bridge 30 seconds after power arrives. Our present board starts unreliably for its first few minutes. The processor and its clock are only rated to -40 °C.

**Fixed limits**

- Board 30 x 30 mm, 5 mm total height including parts, two M2 mounting holes to a cold metal bracket. No room for an external heater or foam.
- Supply 5 V ±5 %, 100 mA absolute maximum. The source shuts off above that, inrush included.
- Four layers at most.
- Still, dry air, -55 to +40 °C.

**Warm, then start**

- Bring the processor and its clock to -35 °C or warmer, then release it early enough to make that first reading on time.
- Whatever controls the warming has to work at -55 °C itself, without help from the processor.
- If the temperature sensing fails, stop heating after 40 seconds and start anyway. A stuck heater must not overheat the processor on a +40 °C day.
- Once running, keep the processor above -40 °C with whatever power is left over.

**What it runs**

- STM32G431 in its 7 mm QFN, for existing firmware.
- One 350 ohm pressure bridge on a 10 cm cable, 2 mV/V, ten readings a second, 0.1 % of full scale.
- RS-485 to the host, 115200 baud, 1 m of cable, on the same connector as power.
- Total when running, without heating: about 0.3 W from the 5 V input.

**The difficulty**

Half a watt for 30 seconds is 15 J at best. Spread over the whole board that buys about 5 °C, and the bracket will take some of it. The heat has to stay around the processor, yet every ground, supply and signal connection to it is also a way out. The board must still survive handling and vibration.

Full scale from the bridge is under 10 mV, so a temperature gradient across its input connections, or the heater switching, will show up as pressure.

Heater type, control method and converter are open. Parts away from the warm area need a genuine -55 °C rating.
