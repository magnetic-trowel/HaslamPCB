# "Still turning" lamp for a bandsaw

An old bandsaw runs down in near silence. This board flashes a red lamp for as long as the wheel turns.

A magnet goes on the lower wheel, not the motor, because a belt can slip or break. A magnetic sensor sits about 5 mm away on a 2 m lead that runs past a 1.5 kW single-phase motor and its starting switch. The magnet passes for roughly 2 % of each turn, at anything from 900 rpm down to 10.

| Lamp | Meaning |
|---|---|
| Red, flashing | Turning, 10 rpm or faster |
| Green | Stopped, sensor connected |
| Amber | Sensor lead cut or shorted |
| Dark | No power, trust nothing |

At 10 rpm there are six seconds between pulses, so red must outlast that gap, yet go out within 10 seconds of the last pulse. A wheel parked with the magnet facing the sensor is stopped. At power-up, assume the wheel is turning until proven otherwise. Motor noise must not light red or, far worse, put it out.

Red has to catch the eye from 5 m in a bright workshop. Power is a 12 V plug-in adapter of its own. The sealed box sits on the saw's shaking frame.

No microcontroller. Recommend the sensor. This is a warning, not a brake or an interlock, and it controls nothing.
