# OpenTherm gateway with fail-to-thermostat bypass

Sits in the two-wire OpenTherm link between a room thermostat and a modulating boiler. Reads every message, changes some (setpoint, hot water), reports over Wi-Fi to home automation. Lives next to the boiler, 0 to 50 °C.

**Boiler port.** Acts as the thermostat. Drives line voltage: 7 V max low, 15 to 18 V high. Reads current: 5 to 9 mA low, 17 to 23 mA high.

**Thermostat port.** Acts as the boiler. Drives those currents, reads those voltages and powers the thermostat from the line. Never above 42 V open circuit.

Both ports: polarity-free, screw terminals, up to 50 m of untwisted pair, 1 kbit/s Manchester, edges under 50 µs.

**Bypass.** Power lost, firmware hung or board unplugged: thermostat wired straight to boiler within 1 s, no software involved. Gateway drivers must be off the line before the two ports join. Shorted boiler wires mean full heat demand, so no single fault or transition may leave them shorted.

**Isolation.** Boiler port isolated from the logic and USB side, functional, 1 kV. In bypass the thermostat wiring joins the boiler loop, and the isolation must still hold.

**Power.** 5 V, 1 A USB-C adapter. No mains on the board.

**Controller.** ESP32-family module, on-board antenna, USB flashing. LEDs: link on each port, Wi-Fi, bypass. One button forces bypass.

Two layers preferred. Line circuits and hang detection are up to you.
