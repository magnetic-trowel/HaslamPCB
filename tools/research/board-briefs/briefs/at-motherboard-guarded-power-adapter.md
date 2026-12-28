# ATX to AT power adapter that saves old motherboards

A modern PC supply will push 20 A or more into a shorted tantalum capacitor on an 8088-to-Pentium motherboard without noticing, and the tracks burn off. This adapter sits between ATX supply and old board, and cuts the power first.

**In and out**
- 24-pin ATX input. Output on a keyed connector for my own cable to the old P8/P9 plugs.
- +5 V up to 8 A, +12 V up to 4 A, -12 V up to 0.5 A, -5 V up to 0.1 A, and Power Good.
- New supplies have no -5 V, some no -12 V either. The -5 V must be there regardless; -12 V only if the supply has it.

**Protection**
- Separate limit switches for each main rail, eight steps: 1.5 to 8 A on 5 V, 0.2 to 4 A on 12 V.
- Slow mode rides through 125 % of the limit for 150 ms, because these boards and their fans gulp current at start. Fast mode trips within 5 ms.
- A dead short is cut within 20 µs in either mode.
- 12 V leaking into the 5 V rail on a faulty board is a classic chip killer. Cut if 5 V rises above 5.6 V.
- Any trip removes all four rails together and stays off until I press the button. After that, nothing may still feed the dead board.
- The -5 V and -12 V outputs survive a short.
- The short and overvoltage cuts must work with the processor crashed. Replaceable 10 A and 5 A fuses back them up.

**Losses**
- No more than 150 mV lost on 5 V at 8 A, plug to plug, fuse included.

**Controls**
- A small OLED showing volts and amps for both main rails, 2 % accurate from 1 A up, and which rail tripped.
- On/off button, status LED, USB for firmware updates. Plugging in USB must not power the old board.
- Runs from the supply's 5 V standby, awake before the main rails.

It sits bare on the bench, so 100 x 80 mm at most. Connectors, switches and fuse holders through-hole, please. Two layers preferred, heavier copper is fine.
