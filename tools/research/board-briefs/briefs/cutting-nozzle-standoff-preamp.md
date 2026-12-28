# Capacitive standoff preamp for a fiber-laser cutting head

**Function.** Measures the gap between an insulated cutting nozzle and the sheet, so the Z axis can follow warped metal. The board is potted into a pocket just above the nozzle.

**Limits**

| | |
|---|---|
| Working gap | 0.5 to 1.5 mm, resolving 0.02 mm |
| Approach range | out to 10 mm, 1 mm resolution is enough there |
| Bandwidth | 1 kHz |
| Drift | under 0.1 mm at 1 mm gap while the board warms from 25 to 70 °C |
| Pocket | 40 x 20 mm, 8 mm deep including parts on both sides |

**Interfaces**

- Nozzle: a spring pin from the nozzle holder, landing at one short end. A metal sleeve around it, insulated from both nozzle and head, has its own spring pin; the board may drive it as a shield.
- Controller: one SMA on the opposite end, 50 ohm coax, 10 m in a moving cable chain. The same coax carries 12 V DC up to the board, 50 mA maximum, and the signal down. We build the other end. It measures frequency, 1 to 4 MHz, to 50 ppm every 0.5 ms and wants at least 200 mV peak to peak into 50 ohm.
- Head body: earthed, as is the sheet; one M2 screw can bond the board to it.

**What makes it difficult.** The nozzle face is about 10 mm across. At 1 mm that is roughly 0.7 pF, and 0.02 mm changes it by some 14 fF. The stray capacitance to the head body is many times larger and moves with temperature. Cable flexing and supply ripple must not shift the reading.

The nozzle collects spatter and plasma charge, and people touch it. It must survive 8 kV contact discharge, but protection parts on that node bring capacitance and leakage of their own. During piercing the plasma may swamp the reading; recovery within 1 ms is fine.

When the nozzle hits the sheet it is a dead short. The controller must be able to tell that apart from a very small gap and from a broken cable.

The controller linearises frequency to distance. The sensing method is open.
