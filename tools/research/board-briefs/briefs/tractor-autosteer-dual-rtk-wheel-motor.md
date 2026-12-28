# Tractor autosteer controller: dual-antenna RTK, IMU and wheel motor drive

One board in one sealed box in the cab, replacing the stack of modules we now fit when we retrofit guidance to older tractors. The guidance software itself runs on a tablet.

**Connections**

| What | Detail |
|---|---|
| Tractor supply | 12 V nominal, 9 to 16 V running |
| Motor supply | separate pin: the same battery, or 24 V from a step-up converter we already use |
| Steering output | brushed wheel motor, 10 A continuous, 20 A for one second; or a 12 V hydraulic valve at up to 3 A |
| GNSS antennas | two active L1/L2 types on 5 m coax, powered by us, 50 mA each at most |
| Wheel angle sensor | 5 V supply, 0.5 to 4.5 V ratiometric, 4 m cable |
| Steering feedback | motor encoder pulses, or a 0.5 to 4.5 V pressure sensor on valve tractors |
| Engage button, foot switch | contacts to chassis |
| Tablet | 100 Mbit Ethernet, which also brings in the RTK corrections |
| Vehicle bus | one CAN port, 250 kbit/s |

Everything except the antennas and Ethernet goes through a 23-way Ampseal to suit existing harnesses. Antennas are on SMA.

**Processing.** Our firmware runs on a Teensy 4.1, which will be soldered down as a module. The receivers are two u-blox ZED-F9P, one feeding the other so that the pair gives heading as well as position. With the antennas 1.5 m apart I expect 2 cm and about 0.3 degree. Heading arrives only about five times a second, so an inertial sensor has to carry the steering loop in between at 100 Hz.

**Letting go.** When the driver grabs the wheel, the drive has to stop even if the processor has crashed with its outputs stuck on. The foot switch must cut it within 20 ms. A motor current that stays above a limit for 100 ms must cut it too; we set that limit per tractor, up to 25 A, and the shorter starting peak must not trip it. A broken foot switch wire counts as pressed. After any trip the drive stays off until the engage button is pressed again. One shorted transistor must not be able to steer the tractor.

When disengaged, the motor must turn freely. Our present driver brakes it, and drivers complain. A motor turned by hand is a generator, including when the key is off.

**Supply abuse.** Cranking pulls the battery down to 6 V. The receivers, processor and Ethernet must ride through it, because regaining an RTK fix can cost minutes in the field. Steering may drop out. Many of these tractors have no clamp in the alternator, so the unit must survive a load dump of about 100 V lasting 400 ms, as well as a reversed battery.

**What went wrong before.** On an earlier build the satellite signal strength fell by several dB as soon as the motor started, and the fix dropped to metre level. The receivers will now sit centimetres from a 20 A PWM bridge and a switching supply. Signal strength on both antennas should look the same with the motor working hard as with it off.

The box is closed, with no fan, and sees -20 to 60 °C, dust and constant vibration. The motor driver, protection scheme, inertial sensor and supplies are your choice.
