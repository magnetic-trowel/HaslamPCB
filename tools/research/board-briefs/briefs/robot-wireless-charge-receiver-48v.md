# 500 W wireless charging receiver for a 48 V warehouse robot

Our robots park over a floor pad and should charge without contacts. The pad and the pickup coil exist. We need the board between coil and battery: tuning, rectification, charge control and protection.

**Input**
- Pickup coil: 24 µH, off-board, on two bolted lugs. Fixed 85 kHz, series-tuned on your board.
- The pad behaves as a current source. It pushes 12 A rms through the pickup when parked true and up to 16 A rms when parked 30 mm off, whatever voltage we present.

**Output**
- 16-cell LiFePO4 pack, 40 to 58.4 V, on bolted lugs, connected live.
- Charge current set over CAN from 1 to 10 A, within 3 %, tapering at the voltage limit.
- At least 95 % from coil lugs to battery at 54 V, 10 A. That still leaves nearly 30 W of heat.
- Under 1 mA from the battery when away from the pad.

**Behaviour**
- The battery's contactor can open at any instant. The coil keeps pushing, and the voltage climbs out of range in tens of microseconds. The pad notices and stops by itself, but can take 200 ms. The board has to survive that time at 16 A, with no more than 65 V at the battery terminals.
- It must do the same if the robot parks with the battery disconnected and the board unpowered.
- The robot may drive off mid-charge. Nothing should flow back into the coil.
- CAN at 500 kbit/s: report voltage, current, temperatures and fault cause. Protection cannot depend on firmware.

**Mechanical**
- 160 x 100 mm maximum, 20 mm total height, bolted to the aluminium chassis plate for cooling. Sealed bay, no fan, 45 °C air.
- Coil and battery lugs on opposite short ends.

**Watch out for**
- The tuning capacitors carry the full coil current continuously at about 200 V rms. Ordinary ones cook, and drift detunes us.
- The board sits behind the coil's shield but still sees around 100 µT at 85 kHz. A loop of one square centimetre picks up about 5 mV, as much as a current shunt might give you.

How you regulate is open. Pad electronics and foreign-object detection are ours.
