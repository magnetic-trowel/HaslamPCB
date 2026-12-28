# Uno shield that switches lamps and contactors and says what went wrong

Our trainees automate old conveyor rigs with an Arduino Uno R3. Relay boards click and wear, and tell the sketch nothing about a dead bulb or crushed cable. We want solid-state outputs that do.

- **Outputs:** four, switching the positive side, 2 A continuous each, all at once.
- **Supply:** 12 or 24 V nominal, 10-30 V, on its own screw terminals. Someone will connect it backwards. The Uno runs from USB.
- **Loads:** stack lights, small valves, and DC contactor coils up to 15 W with no suppressor fitted. The awkward pair is a 21 W, 12 V filament bulb, which when cold takes over ten times its running current for tens of milliseconds, and an LED beacon drawing only 30 mA.
- **Reporting:** per output, the sketch must tell normal from shorted from disconnected. The bulb must not read as a short, nor the beacon as a broken wire.
- **Faults:** a shorted output survives indefinitely; the others carry on.
- **Reset:** everything stays off while the Uno is resetting, being programmed or unpowered.

It lives in a closed plastic box at up to 50 °C, without a fan, so heat is my main worry. Standard Uno outline and headers, with a display shield stacked on top that uses I2C. Serial stays free too. Remember the Uno's metal USB socket sits right underneath. No isolation needed.
