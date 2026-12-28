# Solenoid driver for a mud-pulse telemetry tool, 125 °C

Our downhole tools signal to surface by snapping a pilot valve in the mud flow. The old driver browned out the survey sensors at every shot, and its pulses went soft when hot.

The lithium stack gives 20 to 30 V, never more than 0.3 A, through about 0.5 ohm. So charge a capacitor bank to 50 V and fire from that. We supply the bank: 5.6 mF of hot-rated tantalum in a potted can on short leads.

The coil is 6 ohms hot, 4.5 cold, about 80 mH, on 1.5 m of wire. Bring it quickly to 4 A until 40 ms in, then hold 0.8 A while the command lasts, normally 300 ms and never over 1 s. On release from hold, current must be gone within 5 ms, its energy put back in the bank. Fastest rate: one pulse every 1.5 s.

The sensors share the battery, so keep disturbance on it under 200 mV through a whole pulse. Idle below 1 mA, excluding bank leakage.

The tool computer sends a 3.3 V fire line and wants "bank ready" and "valve fault" back. If it crashes, the valve releases within 2 s. The bank must be safe a minute after the battery comes off.

It bolts to a rail in a pressure barrel: 38 mm wide, 180 long, 12 high. Still air at 125 °C, 10 g rms vibration. Wires solder on.
