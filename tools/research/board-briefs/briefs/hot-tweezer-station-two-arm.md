# Two-arm hot tweezer controller board

Bench rework station board for micro hot tweezers, built around the JBC AN115 nano tweezers our technicians already own.

**Limits**

| Item | Value |
|---|---|
| Supply | 24 V DC, 4 A brick, output floating from earth |
| Heat per arm | 22 W average, independently controlled |
| Heater resistance | unpublished; design for 2 Ω, so 12 A while switched on |
| Set range | 200 to 400 °C, hard stop at 490 °C |
| Sensor | thermocouple in series with the heater, about 7 to 8 µV/°C |

**Connections**

- Tweezer socket: two heater wires per arm, one shared tip-shell wire, one identification resistor we fit in the plug. About 1.2 m of cable. We remove the two diodes JBC puts in the handle.
- Stand contact, for sleep.
- Rotary knob with push, and a small I2C OLED, on the front.
- USB for firmware and logging, isolated, because the PC is earthed.
- Tip shells to an earth stud, for static.

One arm often sits on a ground plane while the other touches a tiny pad. Each should hold its setting within 5 °C, and one arm going from idle to full power should not move the other's reading by more than 2 °C.

Two degrees is around 15 µV, on the same two wires that carried 24 V and several amps a moment earlier. The heater and cable kick when switched off, and the amplifier has to survive that and settle before each reading. Take at least 40 readings a second per arm. Any millivolt from the other arm's return current reads as a hundred degrees or more.

The brick folds back if both heaters pull their pulses from it directly, and the display must not reset when that threatens.

Safety: an empty socket, unknown plug, broken or shorted cartridge never gets heat. If the firmware hangs, both heaters go off within 50 ms without its help. A switch that fails shorted must not leave a tip heating indefinitely.

Processor, amplifiers, and heater switching and timing are up to you. It lives in a small metal bench case with the socket on the front, USB and power at the back.
