# Heater controller for a herb and seed drying cabinet

I dry herbs, beans and seed in a home-built insulated cabinet with a fan and an electric heater. The plug-in thermostat I used failed with its contacts stuck closed and I lost a whole batch. I'd like a proper controller board to replace it: I set a temperature, it holds it, and I can see both numbers.

**Mains side.** Supply is 230 V, 50 Hz, anywhere from 207 to 253 V, from a socket on a 16 A breaker. The heater is a single 2 kW finned element, purely resistive, so 8.7 A normally and a bit over 9.5 A when the mains is high. The controller's own power comes from the same supply. Live and neutral arrive on screw terminals, and live and neutral go out to the heater on another pair, all for 2.5 mm² wire. The earth wires meet at a stud on the box, and you can have one brought to the board if you want it. The fan has its own switch.

The heater should be switched by a relay. The cabinet stands in a barn, where nobody minds a click every few minutes. Expect about ten on-off cycles an hour, day and night, for three months a year, and I'd like at least five seasons out of it.

I already have a manual-reset safety thermostat bolted to the heater, wired in series with it off the board. It stays. I still want the heater off at power-up, during a reset, if the firmware hangs, and if the sensor is unplugged or shorted.

I also want to know what each batch costs. The board should measure mains voltage, heater current and energy, and show live watts, kWh for this batch and a running total. Within 2 % with the heater on is fine, after one calibration. The totals must survive a power cut.

**Low-voltage side.** The sensor is a 10 kΩ, B 3950, 1 % NTC in a steel sleeve on a 3 m two-core lead that runs through the cabinet beside the heater wiring. Setpoints go from 35 to 70 °C. A reading within 1 °C is good enough, without calibrating each board. On the old thermostat the reading jumped by a couple of degrees whenever the heater switched.

The display is a small 3.3 V I2C OLED module, on a panel in the lid with three push buttons. It connects to a header on the board through a 20 cm ribbon cable. I'll write the firmware in C, so any common microcontroller with a programming header will do.

I'll be touching the sensor sleeve and the buttons, and I'll have a laptop on the programming header while the mains is on. Everything on this side must be safe to touch, properly isolated from the mains.

**The box** is diecast aluminium, earthed, closed, with no vents. It is screwed to the cabinet's steel side, which gets to about 45 °C; the barn itself is 0 to 35 °C, dusty and sometimes damp. The board can be up to 150 x 100 mm with 35 mm of height above it. Mains cables come in through glands along one long side, and the sensor and ribbon must be on the opposite long side. Metal is close to the board all round, underneath too.

The low-voltage supply, on-board fusing and choice of parts are up to you. Two layers, please. No Wi-Fi.
