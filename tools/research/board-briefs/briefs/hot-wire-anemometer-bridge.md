# Constant-temperature hot-wire anemometer channel

One analog channel for student turbulence measurements in a teaching wind tunnel, air at 0 to 50 m/s. A feedback bridge holds the wire at a fixed resistance; bridge voltage is the signal.

**Probe**
- Tungsten wire, 5 µm by 1.2 mm, about 3.4 ohm cold, run at 1.8 times cold resistance
- Needs roughly 35 to 100 mA depending on air speed; must never see more than 150 mA
- On 5 m of 50 ohm coax, BNC at the board
- Cold resistance varies between probes, 3 to 4.5 ohm; students set the operating point with a multi-turn control

**Performance**
- 30 kHz bandwidth at 20 m/s, stable with that cable
- Output noise under 1 mV rms over that bandwidth, at unity output gain
- Buffered output with offset and gain adjustment, BNC, 2 m to a ±5 V digitiser

**Operation**
- Standby/run switch and a status LED. Power-up, power loss and a probe unplugged or reconnected while running must all end in standby
- Square-wave test input, BNC, for tuning the response with a scope

**Supply:** 12 V DC plug-in adapter, 1 A. The digitiser is mains-earthed.

**Watch for:** the loop closes through the cable, and oscillation destroys the wire in moments. And 50 milliohms of drift in a contact or the adjustment control looks like a change in wind speed.

No microcontroller. The board goes in a small metal box.
