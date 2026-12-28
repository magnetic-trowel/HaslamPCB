# Six-pump reef doser that cannot stick on

A dosing pump that keeps running can kill a reef tank overnight, and owners do report pumps that show "off" in the app while still turning. This is a standalone Wi-Fi doser for home aquariums in which a crash, a bug or one failed part cannot empty a bottle into the tank.

**Pumps and power**
- Six peristaltic pumps with bipolar stepper motors, 12 V supply, 0.5 A per phase, about 40 ml/min
- Only one runs at a time; they should be quiet enough for a living room
- 12 V, 2 A wall adapter
- One keyed plug per pump; somebody will unplug one while it is turning

**Control**
- ESP32-family module, because our firmware is ESPHome
- Keeps time and carries on with the schedule when Wi-Fi or mains has been away
- USB for first programming, one button, a status light per pump

**The limiter**
- Separate from the processor and its firmware, it cuts motor power to all six pumps
- Normal dosing needs about 20 s of pump time an hour. The limiter allows roughly 60 s in any hour, about 40 ml, then latches off until someone presses the button
- Stopping and restarting, or rebooting in a loop, must not earn fresh time; only unplugging the adapter may start a new hour
- Calibration needs one 3-minute run. A press of the button permits exactly one; a button stuck down with salt must not permit another
- The processor can see that the limiter has tripped, and can check that motor power really goes away, so a dead limiter gets noticed

The dangerous cases are firmware that keeps stepping happily and a driver enable shorted on, so that a second pump turns along with the first.

**Surroundings**
It hangs in the cabinet under the tank: 15 to 40 °C, humid, with salt creeping along every cable into the connectors. An hour is a long time to measure with a circuit that a little leakage can upset, and leakage should err towards stopping the pumps. We can coat the board but not the connectors.

How the limiter keeps time, the stepper drivers and the board shape are open. Tank sensors and heaters are out of scope.
