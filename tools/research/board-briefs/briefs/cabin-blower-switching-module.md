# Switch-mode replacement for a 1990s car heater fan module

The potted speed module in this car is linear: at mid speed it burns roughly 40 W, and when the fan drags it cooks. I want one that runs cool.

Connections:

- battery (9 to 16 V) and ground, 1.5 m long
- the brushed motor's negative lead; its positive is tied to battery
- control from the climate computer, which can supply almost no current: the fan starts at 3.8 V and is flat out by 4.2 V
- thin feedback wire, formerly joined to that negative lead: near battery voltage when stopped, near zero flat out

Design for 20 A continuous; fused at 30 A.

The climate computer closes its speed loop through that feedback wire, expecting a linear stage. It must not hunt or log a fault.

It sits behind the radio on unshielded leads. AM and FM reception must be as good with the fan on as off.

Total loss under 10 W at any speed. A stalled motor means high current and no cooling air: the module must protect itself and recover once the fan is free. If the power switch itself fails shorted, something must prevent a fire. With control low, draw under 1 mA.

Board 70 x 50 mm at most, parts to 25 mm tall, on the aluminium plate that closes the duct opening. Condensation, -30 to 80 °C, car transients, reversed battery.
