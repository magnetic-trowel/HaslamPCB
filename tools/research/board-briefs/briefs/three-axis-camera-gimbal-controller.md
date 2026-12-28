# Three-axis brushless gimbal controller for a 1.5 kg camera

An operator walks with a 1.5 kg camera on a handheld rig, and the picture has to look as though it were on rails. That is the whole product. Until now we have bought in the electronics; the next model gets our own controller.

The board sits in a closed plastic box behind the grip, 60 x 50 mm at most. It drives three gimbal motors, pan, tilt and roll, each about 10 ohms between phases with no position sensor. Power is a 3S or 4S lithium pack, 9 to 17 V, plugged in live. A balanced camera needs perhaps 0.3 A per motor; a badly balanced one or a gust needs up to 1 A, sometimes on all three at once. A motor held still at 1 A should be fine for ten minutes in a 35 °C room, though a full 4S pack would push much more than that through 10 ohms, so current needs limiting. Less than 1 A is fine as a 3S pack runs down.

The orientation sensor is a separate little board of ours on the camera plate, a common 3.3 V six-axis MEMS part that speaks SPI or I2C. Its 300 mm lead runs down the same hollow arms as the motor wires, touching them. We read it 1000 times a second. On the bought-in units, one corrupted reading shows up as a twitch in the footage, and an occasional locked-up bus drops the camera. We can add a few parts at the sensor end, but the lead must stay thin: eight cores at most.

On any fault (sensor gone, driver fault, processor stuck, pack nearly flat) the motors should go limp. Not braked, not one last kick. The camera is balanced, so limp is safe.

Also needed:
- a two-axis analogue thumbstick and two buttons on the grip, 150 mm of wire
- USB-C for tuning and firmware, often used with the pack connected
- a status light

A microphone may be on the camera, so nothing should whine. Our firmware people know STM32 and would like to stay with it. Motor drivers, whether you sense phase current, and the connectors are your choice.
