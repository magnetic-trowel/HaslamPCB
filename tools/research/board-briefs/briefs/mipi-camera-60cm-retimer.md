# Four-lane camera link booster for a 60 cm flat cable

The camera in our robot's head sits 60 cm from the computer in its torso. Over a plain flat cable we get CRC errors at full rate, and the camera browns out when it starts streaming. We need a small inline board at the computer end: long cable in, 5 cm cable out.

**Link**
- MIPI CSI-2 over D-PHY, four data lanes plus clock, 1.5 Gbit/s per lane.
- The long cable with its connectors loses about 4 dB at 750 MHz.
- The 1.2 V low-power signalling between bursts has to get through too. We had something like the SN65DPHY440SS in mind.

**Cables**
- Both connectors are 22-way, 0.5 mm flat-flex, with the Raspberry Pi four-lane camera pinout used on the CM5IO.
- Both cables have their contacts on the same side at each end. Today one joins computer and camera directly. With the board in between, each end must still find every signal where it does now; we cannot swap lanes in software.
- The camera's I2C (3.3 V, 400 kHz) and two control lines pass through.

**Power**
- The camera wants 3.0 to 3.6 V at its own connector, idle or busy. It takes 60 mA idle, 200 mA streaming and 300 mA in peaks.
- The cable's supply path measures 1.2 ohm out and back, so the host's 3.3 V arrives too low.
- Run the board and camera from the robot's 5 V (within 5 %), on a small locking plug. The host's 3.3 V has nothing to spare; use it only to see that the computer is on.
- With the computer off, the camera must be off, and nothing may leak back into the computer.

**Fit**
- About 35 x 30 mm and 7 mm thick with parts, flat cables leaving from opposite edges, two M2 screws.
- Sealed torso, 60 °C air.

**What worries us**
Five fast 100 ohm pairs with 200 mV signals cross a tiny board that also holds the camera's supply. Upset their impedance or timing and we lose the margin we came for.

**Up to you**
Supplies, connector faces and layer count. We want to try equaliser and drive settings on the bench. No microcontroller, please.
